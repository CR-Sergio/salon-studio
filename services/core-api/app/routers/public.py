"""Rutas públicas con enlace firmado (sin sesión): B04 propuesta en línea y acceso del anfitrión (P-43).

Op §2.3: "El cliente recibe el enlace en su WhatsApp … acepta la propuesta desde el portal". Aceptar = aceptación en
línea + apartado de 48 h (DATE_HOLD). El anticipo lo registra el ejecutivo (P-16, PaymentProvider MANUAL).
"""
from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock, modules, proposals, ratelimit, storage
from app.activity import log
from app.agenda import confirmed_elsewhere, hours_left, taken_by_other
from app.db import get_db
from app.hosts import lock_host, token_hash
from app.models import AIRenderCache, EventStatus, HostInvite, Lead, Location, Module, Quotation, QuotationStatus, Tenant, User
from app.routers import quotations as qr
from app.routers.business_rules import get_rules
from app.routers.bot_tools import _actor
from app.security import hash_password
from app.tenant_settings import brand_of, event_label, public_name, settings_of

router = APIRouter(prefix="/api/v1/public", tags=["Público (enlace firmado)"])
LINK_FAILS = (20, 300)  # 20 enlaces inválidos cada 5 min por IP
UNAVAILABLE = "Esta propuesta ya no está disponible. Escribe a tu asesor."  # el cliente no ve el motivo (lead archivado)
CONFIRMED_ELSEWHERE = "Tu fecha ya está confirmada con otra cotización. Escribe a tu asesor."


def _link_limit(request: Request) -> str | None:
    """La llave del límite por IP, o None con la IP compartida del proxy local: si no, 20 enlaces basura de cualquiera
    dejarían fuera a todos los clientes (misma regla que el login). Los tokens no se adivinan: HMAC de 128 bits y 256 bits."""
    ip = ratelimit.client_ip(request)
    if ratelimit.is_shared(ip):
        return None
    ratelimit.check(f"public:{ip}", LINK_FAILS)
    return f"public:{ip}"


def _quotation(db: Session, token: str, request: Request, lock: bool = False) -> Quotation:
    key = _link_limit(request)
    qid = proposals.verify(token)
    q = db.get(Quotation, qid, with_for_update=lock) if qid else None  # lock: dos "aceptar" a la vez no apartan dos veces
    if q is None or q.status not in (QuotationStatus.SENT, QuotationStatus.ACCEPTED, QuotationStatus.EXPIRED):
        if key:
            ratelimit.fail(key)
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Esta propuesta no existe o el enlace ya no es válido")
    return q


def _proposal_out(db: Session, q: Quotation) -> dict:
    lead, tenant = db.get(Lead, q.lead_id), db.get(Tenant, q.tenant_id)
    location = db.get(Location, q.location_id) if q.location_id else None
    out = qr._out(db, q, q.breakdown_json or {})
    executive = db.get(User, lead.assigned_user_id) if lead.assigned_user_id else None
    renders = db.scalars(select(AIRenderCache.rendered_image_url).where(AIRenderCache.quotation_id == q.id, AIRenderCache.rendered_image_url.is_not(None))
                         ) if modules.why_off(tenant, Module.AMBIENTACION_IA) is None else []  # igual que el PDF
    settings = settings_of(db, tenant.id)
    whatsapp = modules.why_off(tenant, Module.WHATSAPP_COMERCIAL) is None
    return {"tenant": public_name(tenant, settings), "brand": asdict(brand_of(tenant, settings)), "timezone": tenant.timezone, "folio": q.quote_number, "status": q.status.value, "valid_until": q.valid_until,
            "client": " ".join(filter(None, [lead.first_name, lead.last_name])), "event_type": lead.event_type.value if lead.event_type else None,
            "event_type_label": event_label(settings, lead.event_type.value) if lead.event_type else None,
            "event_date": q.event_date, "location": location.name if location else None, "guests": q.guest_count,
            "executive": executive.full_name if executive else None,
            "items": [{"name": i.item_name, "category": i.category.value, "quantity": str(i.quantity), "unit_price": str(i.unit_price),
                       "total": str(i.line_total)} for i in out.items],
            "breakdown": out.breakdown, "accepted_at": out.accepted_at, "hold_expires_at": out.hold_expires_at,
            "hold_hours": hours_left(out.hold_expires_at) if out.hold_expires_at else get_rules(db, q.tenant_id).tentative_hold_hours,
            "event_confirmed": out.event_id is not None and out.event_status != EventStatus.CANCELLED,
            "event_cancelled": out.event_status == EventStatus.CANCELLED, "date_held_by_other": out.date_held_by_other,
            "date_confirmed_elsewhere": out.date_confirmed_elsewhere,
            "unavailable": lead.archived_at is not None and out.event_id is None, "whatsapp": whatsapp,
            "date_passed": qr.date_passed(db, q.tenant_id, q.event_date),
            "renders": [storage.presign(storage.key_of(u), "public", "get", 3600) for u in renders],
            "cancellation_policy": sorted(get_rules(db, q.tenant_id).cancellation_policy_json or [], key=lambda t: -t["min_days_before"]),
            "payment": proposals.PAYMENT_PROVIDER.instructions(public_name(tenant, settings), whatsapp)}


@router.get("/proposals/{token}", summary="B04: la propuesta del enlace firmado")
def get_proposal(token: str, request: Request, db: Session = Depends(get_db)):
    q = _quotation(db, token, request)
    if qr._expire_if_due(db, q):
        db.commit()
    return _proposal_out(db, q)


class AcceptIn(BaseModel):
    accept_terms: bool


@router.post("/proposals/{token}/accept", summary="B04: aceptación en línea + apartado de 48 h (el anticipo lo registra el ejecutivo)")
def accept_proposal(token: str, body: AcceptIn, request: Request, db: Session = Depends(get_db)):
    if not body.accept_terms:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Acepta los términos y la política de cancelación")
    q = _quotation(db, token, request, lock=True)
    lead = db.get(Lead, q.lead_id)
    actor = _actor(db, q.tenant_id, lead, label="Cliente en línea")
    if q.status == QuotationStatus.SENT:
        if lead.archived_at is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, UNAVAILABLE)
        if confirmed_elsewhere(db, q):
            raise HTTPException(status.HTTP_409_CONFLICT, CONFIRMED_ELSEWHERE)
        qr.accept_quotation(q.id, request, actor, db)  # vencida → 409 con su mensaje
        db.commit()
        # Solo al aceptar (security-review 20/11/2026): repetir el POST con el enlace no renueva el apartado de 48 h
        if taken_by_other(db, q):  # la aceptación queda; B04 y A03 avisan que la fecha ya no está y el asesor contacta
            log(db, lead, actor, "HOLD", f"La fecha {q.event_date:%d/%m/%Y} ya no estaba disponible: la tiene otro prospecto")
            db.commit()
        elif not qr._event(db, q):
            try:
                qr.hold_date(q.id, actor, db)  # mismo apartado de 48 h de la Fase 1
            except HTTPException as lost:  # otro lo tomó en este instante: la aceptación queda, como arriba
                if lost.status_code != status.HTTP_409_CONFLICT:
                    raise
                db.refresh(lead)  # pudieron archivarlo después de aceptar
                why = (f"No se apartó el {q.event_date:%d/%m/%Y}: el lead está archivado" if lead.archived_at
                       else f"La fecha {q.event_date:%d/%m/%Y} ya no estaba disponible: la tiene otro prospecto")
                log(db, lead, actor, "HOLD", why)
                db.commit()
    db.refresh(q)
    return _proposal_out(db, q)


def _invite(db: Session, token: str, request: Request) -> tuple[HostInvite, User]:
    key = _link_limit(request)
    inv = db.scalar(select(HostInvite).where(HostInvite.token_hash == token_hash(token)).with_for_update())
    if inv is None or inv.used_at is not None or inv.expires_at < clock.now_utc():
        if key:
            ratelimit.fail(key)
        raise HTTPException(status.HTTP_404_NOT_FOUND, "El enlace ya se usó o venció. Pide uno nuevo a tu asesor.")
    return inv, db.get(User, inv.user_id)


@router.get("/host-invites/{token}", summary="P-43: datos del acceso del anfitrión")
def get_invite(token: str, request: Request, db: Session = Depends(get_db)):
    inv, user = _invite(db, token, request)
    tenant = db.get(Tenant, inv.tenant_id)
    settings = settings_of(db, tenant.id)
    return {"tenant": public_name(tenant, settings), "brand": asdict(brand_of(tenant, settings)), "name": user.full_name, "needs_email": user.email.endswith("@pendiente.salon-studio.example")}


class InviteIn(BaseModel):
    email: EmailStr | None = None
    password: str = Field(min_length=10, max_length=72)


@router.post("/host-invites/{token}", summary="P-43: el anfitrión define su contraseña (y su correo) con el enlace de un solo uso")
def use_invite(token: str, body: InviteIn, request: Request, db: Session = Depends(get_db)):
    owner = db.scalar(select(User).join(HostInvite, HostInvite.user_id == User.id).where(HostInvite.token_hash == token_hash(token)))
    if owner:
        lock_host(db, owner)
    inv, user = _invite(db, token, request)
    if user.email.endswith("@pendiente.salon-studio.example"):
        if not body.email:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Escribe tu correo para entrar a tu panel")
        email = body.email.lower()
        if db.scalar(select(User.id).where(User.email == email, User.id != user.id)):
            raise HTTPException(status.HTTP_409_CONFLICT, "Ese correo ya tiene una cuenta; usa otro o pide ayuda a tu asesor")
        user.email = email
    try:
        user.password_hash = hash_password(body.password)
    except ValueError:  # InviteIn cuenta letras; bcrypt cuenta bytes
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "La contraseña es demasiado larga. Usa una más corta: las letras con acento y la ñ ocupan el doble.") from None
    user.session_version = (user.session_version or 0) + 1
    inv.used_at = clock.now_utc()
    db.commit()
    ratelimit.clear_login_failures(user.email)
    return {"ok": True, "email": user.email}


