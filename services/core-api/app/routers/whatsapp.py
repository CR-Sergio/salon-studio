"""Fase 3 · Sprint 9 (docs/PLAN_FASE3.md, P-38/P-39/P-40 aprobadas 14/11/2026).

- Rutas internas para whatsapp-broker, firmadas con INTERNAL_SECRET (mismo patrón que ai-pipeline → core-api):
  autorizar un envío (módulo + consumo contra `max_whatsapp_month`), base de conocimiento del tenant (RAG) y GPU ocupada.
- Simulador (WHATSAPP_SIMULATOR=1, nunca en producción): el portal "escribe" como un teléfono; el core-api arma el
  payload de Meta, lo firma con el App Secret del canal simulado y lo manda al MISMO webhook del broker.
- Panel del dueño: credenciales de Meta por tenant (Fernet), prueba de conexión (la hace el broker) y cola de fallidos.
"""
import hashlib
import hmac
import json
import secrets
import time
import uuid
from datetime import datetime, timedelta
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import ai, clock, modules, outgoing
from app.config import WHATSAPP_BROKER_URL, WHATSAPP_SIMULATOR
from app.db import get_db
from app.models import (AiJob, AiJobStatus, AiProvider, DecorationCatalog, Event, EventDetails, EventStatus, Location, Module, Tenant, UsageEvent, UsageKind, User,
                        WaChannel, WaContact, WaMessage, WaTemplate)
from app.phones import to_e164
from app.schemas import Phone, PlainText
from app.routers.business_rules import get_rules
from app.security import crm_user, platform_owner

internal = APIRouter(prefix="/api/v1/internal/whatsapp", include_in_schema=False)
router = APIRouter(prefix="/api/v1/whatsapp", tags=["WhatsApp"])
platform = APIRouter(prefix="/api/v1/platform", tags=["Plataforma · WhatsApp"])

MODULE_BY_KIND = {"COMMERCIAL": Module.WHATSAPP_COMERCIAL, "GUESTS": Module.WHATSAPP_INVITADOS}
# Plantillas mínimas del plan (§2); en el simulador nacen aprobadas, en Meta se sincronizan desde la Graph API
SEED_TEMPLATES = [("hello_world", "UTILITY"), ("invitacion_evento", "UTILITY"), ("recordatorio_cita", "UTILITY"),
                  ("cotizacion_lista", "UTILITY"), ("pase_listo", "UTILITY"), ("encuesta_evento", "MARKETING"),
                  ("aviso_cancelacion", "UTILITY"), ("acceso_anfitrion", "UTILITY")]  # P-43


# ---------- rutas internas (broker → core-api) ----------
async def signed_body(request: Request) -> dict:
    raw = await request.body()
    if not ai.verify(raw, request.headers.get("X-Signature")):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Firma inválida")
    body = json.loads(raw)
    if body.get("exp", 0) < time.time():
        raise HTTPException(status.HTTP_403_FORBIDDEN, {"code": "EXPIRED", "message": "La petición venció"})
    return body


def _tenant(db: Session, tenant_id: str) -> Tenant:
    tenant = db.get(Tenant, uuid.UUID(tenant_id))
    if tenant is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tenant no encontrado")
    return tenant


@internal.post("/authorize-send")
def authorize_send(body: dict = Depends(signed_body), db: Session = Depends(get_db)):
    """Capa 2 de los módulos + consumo (P-39): un mensaje saliente solo sale si el módulo está activo y hay cupo."""
    tenant = _tenant(db, body["tenant_id"])
    module = MODULE_BY_KIND.get(body.get("kind", ""))
    guest = body.get("guest") or {}
    if module is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, {"code": "MODULE_NOT_ENABLED", "module": None, "message": "Tipo de mensaje desconocido"})
    off = modules.why_off(tenant, module)
    if off and guest.get("survey_id") and guest.get("purpose") == "ANSWER":  # la encuesta salió con el módulo activo: se termina de contestar
        off = modules.why_off(tenant, Module.WHATSAPP_COMERCIAL)
    if off:
        raise HTTPException(status.HTTP_403_FORBIDDEN, off)
    quantity = max(1, int(body.get("quantity", 1)))
    try:
        if module == Module.WHATSAPP_INVITADOS:  # Sprint 11 · §8.2: evento, pase y sent_at bajo candado, en cada mensaje
            from app.routers.guest_tools import authorize_guest_message  # diferido: guest_tools importa este módulo
            authorize_guest_message(db, tenant.id, guest)
        modules.check_quota(db, tenant.id, UsageKind.WHATSAPP_MESSAGE, quantity)
    except HTTPException as e:
        db.rollback()
        if e.status_code == status.HTTP_429_TOO_MANY_REQUESTS and guest.get("purpose") in ("SURVEY", "CANCEL_NOTICE"):
            outgoing.skip(db, guest)  # Q37: sin cupo no se reintenta
        raise
    charged_at = clock.now_utc()
    modules.record_usage(db, tenant.id, UsageKind.WHATSAPP_MESSAGE, quantity=quantity, at=charged_at)
    db.commit()
    return {"ok": True, "charged_at": charged_at.isoformat()}


@internal.post("/send-failed")
def send_failed(body: dict = Depends(signed_body), db: Session = Depends(get_db)):
    """El proveedor no aceptó un mensaje ya autorizado: se devuelve al cupo del plan y se borra su marca de enviado."""
    tenant, guest = _tenant(db, body["tenant_id"]), body.get("guest") or {}
    charged_at = datetime.fromisoformat(body["charged_at"]) if body.get("charged_at") else None
    if outgoing.is_outgoing(guest):
        outgoing.failed(db, tenant.id, guest, not_after=charged_at if body.get("provider_message_id") else None)
    else:
        from app.routers.guest_tools import unmark_sent  # diferido, como arriba
        # con id de Meta el aviso llegó después (webhook): puede repetirse y puede haber ya un reenvío
        ref = uuid.uuid5(uuid.NAMESPACE_URL, str(body["provider_message_id"])) if body.get("provider_message_id") else None
        unmark_sent(db, tenant.id, guest, not_after=charged_at if ref else None)
        if ref:
            modules.lock_tenant(db, tenant.id)  # después de la invitación, en el mismo orden que authorize-send
        if not ref or not db.scalar(select(UsageEvent.id).where(UsageEvent.tenant_id == tenant.id, UsageEvent.ref_id == ref)):
            modules.record_usage(db, tenant.id, UsageKind.WHATSAPP_MESSAGE, ref_id=ref, quantity=-1, at=charged_at)
    db.commit()
    return {"ok": True}


def _s(text: str) -> str:
    """Una sola puntuación final ("Monterrey, N.L." + "." no da "N.L..", MrM 14/11/2026)."""
    text = text.strip()
    return text if text.endswith((".", "!", "?")) else f"{text}."


def _p(value) -> str:
    """30.00 → "30", 12.50 → "12.5": porcentajes como los diría una persona."""
    return f"{float(value):g}"


def knowledge_docs(db: Session, tenant_id: uuid.UUID) -> list[dict]:
    """Fuentes del RAG (P-40) en frases. Sin precios: las cifras solo salen del motor (guardarrail 2)."""
    docs = []
    for item in db.scalars(select(DecorationCatalog).where(DecorationCatalog.tenant_id == tenant_id, DecorationCatalog.archived_at.is_(None),
                                                               DecorationCatalog.offered())):
        docs.append({"source_type": "CATALOGO", "source_id": str(item.id),
                     "text": _s(f"Insumo del catálogo: {item.item_name} (categoría {item.category.value.replace('_', ' ').lower()})")})
    for loc in db.scalars(select(Location).where(Location.tenant_id == tenant_id)):
        parts = [_s(f"Recinto: {loc.name}")]
        if loc.address:
            parts.append(_s(f"Dirección: {loc.address}"))
        if loc.banquet_capacity:
            parts.append(f"Aforo para banquete: {loc.banquet_capacity} personas.")
        if loc.cocktail_capacity:
            parts.append(f"Aforo para cóctel: {loc.cocktail_capacity} personas.")
        docs.append({"source_type": "RECINTO", "source_id": str(loc.id), "text": " ".join(parts)})
    docs += event_docs(db, tenant_id)
    rules = get_rules(db, tenant_id)
    tiers = sorted(rules.cancellation_policy_json or [], key=lambda t: -t["min_days_before"])
    cancel = "; ".join(f"con {t['min_days_before']} días o más de anticipación se reembolsa el {_p(t['refund_percentage'])} %" for t in tiers)
    docs += [
        {"source_type": "REGLAS", "source_id": "pagos", "text": (
            f"Esquema de pagos: anticipo del {_p(rules.deposit_percentage)} % para bloquear la fecha; segundo pago del "
            f"{_p(rules.second_payment_percentage)} % {rules.second_payment_days_before} días antes del evento; liquidación del "
            f"{_p(rules.final_payment_percentage)} % {rules.final_payment_days_before} días antes.")},
        {"source_type": "REGLAS", "source_id": "apartado", "text": (
            f"La fecha se puede apartar sin costo por {rules.tentative_hold_hours} horas; sin anticipo, se libera sola. "
            f"Las cotizaciones tienen vigencia de {rules.quote_validity_days} días.")},
        {"source_type": "REGLAS", "source_id": "tolerancia", "text": (
            f"Tolerancia de aforo: {_p(rules.guest_tolerance_percentage)} % de invitados extra de cortesía; arriba de eso se cobra por persona.")},
        {"source_type": "REGLAS", "source_id": "cancelacion", "text": f"Política de cancelación: {cancel}." if cancel else "Sin política de cancelación registrada."},
    ]
    return docs


def event_docs(db: Session, tenant_id: uuid.UUID) -> list[dict]:
    """P-44 · §6.4: EVENT_DETAILS de cada evento que no ha pasado, como EVENTO. Solo el bot de invitados de ESE evento
    lo busca; el comercial lo excluye (un lead no ve datos del evento de otro cliente). Un fragmento por dato."""
    today = clock.tenant_today(db, tenant_id)
    rows = db.execute(select(Event, EventDetails, Location).join(EventDetails, EventDetails.event_id == Event.id)
                      .join(Location, Location.id == Event.location_id)
                      .where(Event.tenant_id == tenant_id, Event.status == EventStatus.CONFIRMED, Event.event_date >= today)).all()
    docs = []
    for ev, d, loc in rows:
        parts = [_s(f"Evento: {ev.title}, el {ev.event_date:%d/%m/%Y}"), _s(f"Anfitriones: {d.host_names}"),
                 _s(f"Lugar: {loc.name}" + (f", {loc.address}" if loc.address else ""))]
        if d.reception_time:
            parts.append(f"La recepción es a las {d.reception_time:%H:%M}.")
        if d.dress_code:
            parts.append(_s(f"Código de vestimenta: {d.dress_code}"))
        if d.parking:
            parts.append(_s(f"Estacionamiento: {d.parking}"))
        if d.menu_options:
            parts.append(_s("Menú: " + ", ".join(m["name"] for m in d.menu_options)))
        if d.rsvp_deadline:
            parts.append(f"Fecha límite para confirmar: {d.rsvp_deadline:%d/%m/%Y}.")
        # un fragmento por dato: la pregunta del invitado es corta y un fragmento largo la diluye en la búsqueda
        docs += [{"source_type": "EVENTO", "source_id": str(ev.id), "text": p} for p in parts]
    return docs


@internal.post("/knowledge")
def knowledge(body: dict = Depends(signed_body), db: Session = Depends(get_db)):
    return {"docs": knowledge_docs(db, _tenant(db, body["tenant_id"]).id)}


@internal.post("/gpu")
def gpu_busy(body: dict = Depends(signed_body), db: Session = Depends(get_db)):
    """P-40: con un trabajo LOCAL en cola o corriendo, el bot contesta en CPU con el modelo chico.
    Cuenta mientras su mensaje siga vigente en la cola (`exp` = creación + JOB_TTL_SECONDS): uno vencido ai-pipeline ya no lo corre."""
    # shortcut: un RUNNING colgado (ai-pipeline murió a media corrida) deja el bot en CPU hasta que vence; columna de latido si molesta
    since = clock.now_utc() - timedelta(seconds=ai.JOB_TTL_SECONDS)
    busy = db.scalar(select(AiJob.id).where(AiJob.provider == AiProvider.LOCAL, AiJob.created_at >= since,
                                            AiJob.status.in_([AiJobStatus.QUEUED, AiJobStatus.RUNNING])).limit(1))
    return {"busy": busy is not None}


@internal.post("/llm")
def llm_config(body: dict = Depends(signed_body), db: Session = Depends(get_db)):
    """P-40 (Sprint 10): el modelo del bot elegido en "Procesamiento IA". La llave sale cifrada (Fernet compartido)."""
    s = ai.get_settings(db)
    db.commit()
    return {"provider": s.llm_provider, "url": s.llm_cloud_url, "model": s.llm_cloud_model,
            "credentials_encrypted": s.llm_credentials_encrypted}


# ---------- broker (core-api → broker) ----------
def _signed_post(path: str, payload: dict, timeout: float = 30) -> httpx.Response:
    raw = json.dumps({**payload, "exp": int(time.time()) + 60}).encode()
    try:
        return httpx.post(f"{WHATSAPP_BROKER_URL}{path}", content=raw, timeout=timeout,
                          headers={"X-Signature": ai.sign(raw), "Content-Type": "application/json"})
    except httpx.HTTPError:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "El broker de WhatsApp no responde")


# ---------- simulador (P-39) ----------
def _require_simulator() -> None:
    if not WHATSAPP_SIMULATOR:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "El simulador de WhatsApp no está activo en este entorno")


def simulator_channel(db: Session, tenant_id: uuid.UUID) -> WaChannel:
    channel = db.scalar(select(WaChannel).where(WaChannel.tenant_id == tenant_id, WaChannel.provider == "SIMULATOR"))
    if channel:
        return channel
    # La página del simulador abre varias peticiones a la vez: la primera que inserta gana y las demás leen su canal
    creds = {"app_secret": secrets.token_urlsafe(32), "verify_token": secrets.token_urlsafe(16), "access_token": "simulador"}
    new_id = db.execute(pg_insert(WaChannel).values(
        id=uuid.uuid4(), tenant_id=tenant_id, provider="SIMULATOR", phone_number_id=f"sim-{tenant_id.hex[:16]}", waba_id="simulador",
        credentials_encrypted=ai.encrypt(creds), credentials_hint="simulador", enabled=True,
    ).on_conflict_do_nothing().returning(WaChannel.id)).scalar()
    if new_id is not None:
        db.add_all(WaTemplate(tenant_id=tenant_id, channel_id=new_id, name=n, category=c, status="APPROVED") for n, c in SEED_TEMPLATES)
    db.commit()
    return db.scalar(select(WaChannel).where(WaChannel.tenant_id == tenant_id, WaChannel.provider == "SIMULATOR"))


class SimReply(BaseModel):
    id: PlainText = Field(min_length=1, max_length=200)
    title: PlainText = Field(min_length=1, max_length=100)


class SimInbound(BaseModel):
    phone: Phone  # E.164 validado
    name: PlainText | None = Field(default=None, max_length=100)
    text: PlainText | None = Field(default=None, min_length=1, max_length=4096)
    reply: SimReply | None = None


def meta_payload(channel: WaChannel, phone_digits: str, body: SimInbound) -> dict:
    """Mismo formato que manda la Meta Cloud API (webhook `messages`)."""
    msg = {"from": phone_digits, "id": f"wamid.SIM.{uuid.uuid4().hex}", "timestamp": str(int(time.time()))}
    if body.reply:
        msg |= {"type": "interactive", "interactive": {"type": "button_reply", "button_reply": body.reply.model_dump()}}
    else:
        msg |= {"type": "text", "text": {"body": body.text}}
    value = {"messaging_product": "whatsapp", "metadata": {"display_phone_number": "simulador", "phone_number_id": channel.phone_number_id},
             "contacts": [{"profile": {"name": body.name or "Contacto simulado"}, "wa_id": phone_digits}], "messages": [msg]}
    return {"object": "whatsapp_business_account", "entry": [{"id": channel.waba_id, "changes": [{"field": "messages", "value": value}]}]}


@router.post("/simulator/messages", summary="Simulador: el teléfono escribe al bot (solo desarrollo, P-39)")
def simulator_send(body: SimInbound, user: User = Depends(crm_user), db: Session = Depends(get_db),
                   _: User = Depends(modules.require_module(Module.WHATSAPP_COMERCIAL))):
    _require_simulator()
    if not body.text and not body.reply:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Escribe un mensaje o elige una opción")
    channel = simulator_channel(db, user.tenant_id)
    raw = json.dumps(meta_payload(channel, body.phone.lstrip("+"), body)).encode()
    secret = ai.decrypt(channel.credentials_encrypted)["app_secret"]
    signature = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    try:
        r = httpx.post(f"{WHATSAPP_BROKER_URL}/api/v1/webhooks/whatsapp", content=raw, timeout=10,
                       headers={"X-Hub-Signature-256": signature, "Content-Type": "application/json"})
    except httpx.HTTPError:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "El broker de WhatsApp no responde")
    if r.status_code != 200:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "El broker rechazó el mensaje")
    return {"ok": True}


@router.get("/simulator/messages", summary="Simulador: conversación de un teléfono (solo desarrollo)")
def simulator_messages(phone: Annotated[PlainText, Query(min_length=7, max_length=40)], user: User = Depends(crm_user), db: Session = Depends(get_db),
                       _: User = Depends(modules.require_module(Module.WHATSAPP_COMERCIAL))):
    _require_simulator()
    try:
        phone = to_e164(phone)
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Revisa el campo: teléfono")
    channel = simulator_channel(db, user.tenant_id)
    contact = db.scalar(select(WaContact).where(WaContact.channel_id == channel.id, WaContact.phone == phone))
    if contact is None:
        return {"mode": "BOT", "messages": []}
    rows = list(db.scalars(select(WaMessage).where(WaMessage.contact_id == contact.id).order_by(WaMessage.created_at.desc(), WaMessage.id.desc()).limit(200)))[::-1]
    raw = _simulator_raw([m.provider_message_id for m in rows if m.direction == "OUT" and MASKED in json.dumps(m.body, ensure_ascii=False)])
    return {"mode": contact.mode, "messages": [{"id": str(m.id), "direction": m.direction, "kind": m.kind, "body": raw.get(m.provider_message_id, m.body),
                                                 "sender": m.sender, "status": m.status, "created_at": m.created_at.isoformat()} for m in rows]}


MASKED = "/anfitrion/acceso/•••"


def _simulator_raw(provider_ids: list[str]) -> dict:
    """Sprint 10b · demo: el broker regresa el enlace del anfitrión completo (solo simulador, 1 h). Si falla, queda •••."""
    if not provider_ids:
        return {}
    try:
        r = _signed_post("/internal/simulator/raw", {"provider_message_ids": provider_ids}, timeout=5)
    except HTTPException:
        return {}
    return r.json() if r.status_code == 200 else {}


@router.get("/simulator/status", summary="¿Está activo el simulador en este entorno?")
def simulator_status(user: User = Depends(crm_user)):
    return {"enabled": WHATSAPP_SIMULATOR}


# ---------- panel del dueño de la plataforma ----------
class MetaCredentials(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    phone_number_id: str = Field(pattern=r"^\d{5,30}$")
    waba_id: str = Field(pattern=r"^\d{5,30}$")
    access_token: PlainText = Field(min_length=20, max_length=1000)
    app_secret: PlainText = Field(min_length=16, max_length=200)
    verify_token: PlainText = Field(min_length=16, max_length=200)


def _channel_out(c: WaChannel) -> dict:
    return {"id": str(c.id), "provider": c.provider, "phone_number_id": c.phone_number_id, "waba_id": c.waba_id,
            "credentials_hint": c.credentials_hint, "enabled": c.enabled, "last_test_ok": c.last_test_ok,
            "last_test_at": c.last_test_at.isoformat() if c.last_test_at else None, "last_test_detail": c.last_test_detail}


def _tenant_or_404(db: Session, tenant_id: uuid.UUID) -> Tenant:
    tenant = db.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Salón no encontrado")
    return tenant


@platform.get("/tenants/{tenant_id}/whatsapp", summary="Canales de WhatsApp del salón (sin secretos)")
def list_channels(tenant_id: uuid.UUID, _: User = Depends(platform_owner), db: Session = Depends(get_db)):
    _tenant_or_404(db, tenant_id)
    return [_channel_out(c) for c in db.scalars(select(WaChannel).where(WaChannel.tenant_id == tenant_id).order_by(WaChannel.created_at))]


@platform.put("/tenants/{tenant_id}/whatsapp", summary="Guarda las credenciales de Meta Cloud API del salón (cifradas, P-39)")
def save_meta_channel(tenant_id: uuid.UUID, body: MetaCredentials, _: User = Depends(platform_owner), db: Session = Depends(get_db)):
    _tenant_or_404(db, tenant_id)
    channel = db.scalar(select(WaChannel).where(WaChannel.tenant_id == tenant_id, WaChannel.provider == "META_CLOUD"))
    other = db.scalar(select(WaChannel).where(WaChannel.phone_number_id == body.phone_number_id))
    if other and (channel is None or other.id != channel.id):
        raise HTTPException(status.HTTP_409_CONFLICT, "Ese número ya está registrado en otro salón")
    if channel is None:
        channel = WaChannel(tenant_id=tenant_id, provider="META_CLOUD")
        db.add(channel)
    creds = body.model_dump(include={"access_token", "app_secret", "verify_token"})
    channel.phone_number_id, channel.waba_id = body.phone_number_id, body.waba_id
    channel.credentials_encrypted = ai.encrypt(creds)
    channel.credentials_hint = f"token {ai.mask(body.access_token)} · número …{body.phone_number_id[-4:]}"
    channel.enabled, channel.last_test_ok, channel.last_test_detail = False, None, None  # credenciales nuevas: hay que probar
    db.commit()
    return _channel_out(channel)


@platform.post("/tenants/{tenant_id}/whatsapp/{channel_id}/test", summary="Prueba la conexión con Meta y sincroniza plantillas (lo hace el broker)")
def test_channel(tenant_id: uuid.UUID, channel_id: uuid.UUID, _: User = Depends(platform_owner), db: Session = Depends(get_db)):
    channel = db.get(WaChannel, channel_id)
    if channel is None or channel.tenant_id != tenant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Canal no encontrado")
    tested = channel.credentials_encrypted
    r = _signed_post(f"/internal/channels/{channel_id}/test", {"channel_id": str(channel_id)})  # la firma cubre el canal
    db.refresh(channel, with_for_update=True)
    if channel.credentials_encrypted != tested:
        raise HTTPException(status.HTTP_409_CONFLICT, "Las credenciales cambiaron mientras se probaban. Vuelve a probar la conexión.")
    result = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    channel.last_test_at, channel.last_test_ok = clock.now_utc(), r.status_code == 200 and bool(result.get("ok"))
    channel.last_test_detail = str(result.get("detail", "Sin respuesta del broker"))[:300]
    channel.enabled = channel.enabled or channel.last_test_ok  # activar exige una prueba exitosa; fallar otra no apaga
    db.commit()
    return _channel_out(channel)


def mask_phone(phone: str | None) -> str:
    if phone is None:
        return "Sin teléfono"
    return f"{phone[:4]}…{phone[-2:]}" if len(phone) > 6 else "…"


@platform.get("/whatsapp/dead-letters", summary="Cola de fallidos: mensajes que el bot no pudo procesar tras 5 intentos")
def dead_letters(_: User = Depends(platform_owner), db: Session = Depends(get_db)):
    rows = db.execute(select(WaMessage, Tenant.name, WaContact.phone).join(Tenant, Tenant.id == WaMessage.tenant_id)
                      .join(WaContact, WaContact.id == WaMessage.contact_id)
                      .where(WaMessage.status == "DEAD").order_by(WaMessage.created_at.desc()).limit(100)).all()
    return [{"id": str(m.id), "tenant": name, "phone": mask_phone(phone), "attempts": m.attempts,
             "last_error": m.last_error, "created_at": m.created_at.isoformat()} for m, name, phone in rows]
