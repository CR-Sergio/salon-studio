"""Proveedor de WhatsApp intercambiable (P-39): SIMULADOR (desarrollo, demos y Playwright) y META_CLOUD.

Toda salida pasa por `send`: ventana de 24 h (fuera de ella solo plantillas aprobadas), autorización del core-api
(módulo + consumo contra `max_whatsapp_month`) y registro en `wa_messages` como OUT.
"""
import json
import logging
import re
import uuid
from collections import deque
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import and_, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app import core_client, identity
from app.config import META_GRAPH_URL, REDIS_URL, WHATSAPP_SIMULATOR, WINDOW_HOURS
from app.crypto import decrypt
from app.db import engine, messages, templates


log = logging.getLogger("broker.providers")


class WindowClosed(Exception):
    """Pasaron más de 24 h desde el último mensaje del contacto: solo se permiten plantillas aprobadas."""


class TemplateNotApproved(Exception):
    pass


RAW_TTL_SECONDS = 3600  # Sprint 10b: el enlace completo solo vive una hora y solo con el simulador


class RedisRawStore:
    def __init__(self, url: str = REDIS_URL):
        import redis
        self.r = redis.Redis.from_url(url, socket_connect_timeout=2)

    def setex(self, key: str, ttl: int, value: str) -> None:
        self.r.setex(key, ttl, value)

    def mget(self, keys: list[str]) -> list[str | None]:
        return [v.decode() if v else None for v in self.r.mget(keys)] if keys else []


class MemoryRawStore:  # pruebas
    def __init__(self):
        self.data, self.ttl = {}, {}

    def setex(self, key: str, ttl: int, value: str) -> None:
        self.data[key], self.ttl[key] = value, ttl

    def mget(self, keys: list[str]) -> list[str | None]:
        return [self.data.get(k) for k in keys]


class SimulatorProvider:
    """No sale nada a internet: el mensaje queda en `wa_messages` y el chat del portal lo muestra."""

    def send(self, channel, to: str, payload: dict) -> str:
        pid = f"wamid.SIMOUT.{uuid.uuid4().hex}"
        if WHATSAPP_SIMULATOR and ACCESS_LINK.search(json.dumps(payload)):
            RAW_STORE.setex(f"wa:sim:raw:{pid}", RAW_TTL_SECONDS, json.dumps(payload))  # demo: el teléfono simulado lo ve completo
        return pid

    def test(self, channel) -> dict:
        return {"ok": True, "detail": "Simulador listo"}


class MetaCloudProvider:
    def __init__(self, client: httpx.Client | None = None):
        self.client = client or httpx.Client(timeout=20)

    def _headers(self, channel) -> dict:
        return {"Authorization": f"Bearer {decrypt(channel.credentials_encrypted)['access_token']}"}

    def send(self, channel, to: str, payload: dict) -> str:
        """`to`: teléfono E.164 o, si el cliente no lo muestra, su identificador (Meta lo pide en `recipient`)."""
        recipient = {"to": to[1:]} if to.startswith("+") else {"recipient": to}
        r = self.client.post(f"{META_GRAPH_URL}/{channel.phone_number_id}/messages", headers=self._headers(channel),
                             json={"messaging_product": "whatsapp", **recipient, **payload})
        r.raise_for_status()  # error de Meta: el worker reintenta y, tras 5, va a la cola de fallidos
        return r.json()["messages"][0]["id"]

    def upload(self, channel, data: bytes, filename: str, mime: str) -> str:
        """Documentos (A06, PDF): Meta los recibe por id de /media, no por enlace a nuestro almacenamiento."""
        r = self.client.post(f"{META_GRAPH_URL}/{channel.phone_number_id}/media", headers=self._headers(channel),
                             data={"messaging_product": "whatsapp", "type": mime}, files={"file": (filename, data, mime)})
        r.raise_for_status()
        return r.json()["id"]

    def test(self, channel) -> dict:
        """GET del número + sincronización de plantillas (P-39 "Probar conexión")."""
        h = self._headers(channel)
        r = self.client.get(f"{META_GRAPH_URL}/{channel.phone_number_id}", headers=h, params={"fields": "display_phone_number,verified_name"})
        if r.status_code != 200:
            return {"ok": False, "detail": f"Meta respondió {r.status_code} al consultar el número"}
        t = self.client.get(f"{META_GRAPH_URL}/{channel.waba_id}/message_templates", headers=h, params={"limit": 100})
        if t.status_code != 200:
            return {"ok": False, "detail": f"Meta respondió {t.status_code} al leer las plantillas"}
        rows = t.json().get("data", [])
        with engine.begin() as conn:
            for tpl in rows:
                stmt = pg_insert(templates).values(
                    id=uuid.uuid4(), tenant_id=channel.tenant_id, channel_id=channel.id, name=tpl["name"], language=tpl.get("language", "es_MX"),
                    category=tpl.get("category", "UTILITY"), status=tpl.get("status", "PENDING"), components=tpl.get("components", []))
                conn.execute(stmt.on_conflict_do_update(constraint="uq_wa_templates_channel_name_lang",
                                                        set_={"status": stmt.excluded.status, "components": stmt.excluded.components}))
        return {"ok": True, "detail": f"Número {r.json().get('display_phone_number', '')} verificado · {len(rows)} plantillas"}


PROVIDERS = {"SIMULATOR": SimulatorProvider(), "META_CLOUD": MetaCloudProvider()}
RAW_STORE = RedisRawStore()


def simulator_raw(provider_ids: list[str]) -> dict:
    """Payloads completos de mensajes del simulador (enlace del anfitrión), por su id de proveedor."""
    ids = [i for i in provider_ids if isinstance(i, str) and i.startswith("wamid.SIMOUT.")][:200]
    return {i: json.loads(v) for i, v in zip(ids, RAW_STORE.mget([f"wa:sim:raw:{i}" for i in ids])) if v}


def window_open(contact, now: datetime | None = None) -> bool:
    last = contact.last_inbound_at
    return last is not None and (now or datetime.now(timezone.utc)) - last < timedelta(hours=WINDOW_HOURS)


ACCESS_LINK = re.compile(r"(/anfitrion/acceso/)[A-Za-z0-9_-]+")


def redact(payload: dict) -> dict:
    """El enlace de acceso del anfitrión (P-43) sale a Meta completo pero en wa_messages (y en A03) queda sin su token."""
    return json.loads(ACCESS_LINK.sub(r"\1•••", json.dumps(payload, ensure_ascii=False)))


def require_template(channel, name: str, lang: str) -> None:
    with engine.connect() as conn:
        ok = conn.execute(select(templates.c.id).where(and_(templates.c.channel_id == channel.id, templates.c.name == name,
                                                            templates.c.language == lang, templates.c.status == "APPROVED"))).first()
    if ok is None:
        raise TemplateNotApproved(name)


EARLY_FAILED: deque = deque(maxlen=500)  # shortcut: en memoria del proceso; con varias réplicas del broker, pasarlo a Redis


def report_failed(channel, provider_id: str) -> None:
    """Un mensaje que Meta aceptó y luego no entregó: el core-api devuelve su cupo y su marca, y queda FAILED. Repetirlo no cambia nada."""
    mine = (messages.c.channel_id == channel.id, messages.c.direction == "OUT", messages.c.provider_message_id == provider_id, messages.c.status == "SENT")
    with engine.connect() as conn:
        body = conn.scalar(select(messages.c.body).where(*mine))
    if body and "cupo_cobrado" in body:
        core_client.send_failed(str(channel.tenant_id), body["cupo_cobrado"]["guest"], body["cupo_cobrado"]["charged_at"], provider_id)
        with engine.begin() as conn:
            conn.execute(update(messages).where(*mine).values(status="FAILED"))


def send(channel, contact, payload: dict, kind: str = "text", module: str = "COMMERCIAL",
         agent_user_id: str | None = None, guest: dict | None = None) -> uuid.UUID:
    """Envía y registra. Lanza WindowClosed, TemplateNotApproved o core_client.SendBlocked antes de gastar cupo."""
    if kind == "template":
        name, lang = payload["template"]["name"], payload["template"]["language"]["code"]
        require_template(channel, name, lang)
    elif not window_open(contact):
        raise WindowClosed()
    if guest and guest.get("purpose") == "PASS" and kind == "location":
        guest = {**guest, "part": "MAP"}
    charged_at = core_client.authorize_send(str(channel.tenant_id), module, guest)
    # así el bot sabe que el texto que sigue contesta a la encuesta
    survey = {"survey_id": guest["survey_id"], "survey_phase": guest.get("phase", "RATING")} if guest and guest.get("survey_id") else {}
    try:
        provider_id = PROVIDERS[channel.provider].send(channel, identity.address_for(contact), payload)
    except Exception:
        try:
            core_client.send_failed(str(channel.tenant_id), None if kind == "location" else guest, charged_at)  # el pase es la imagen, no su mapa
        except Exception as e:  # noqa: BLE001 · el error que importa es el del proveedor
            log.warning("no se pudo avisar al core-api de un envío fallido: %s", type(e).__name__)
        raise
    marked = None  # lo que se devuelve si Meta avisa después que no lo entregó
    if guest and kind != "location":
        marked = {k: guest[k] for k in ("invitation_id", "survey_id", "notice_id", "purpose") if k in guest}
    charged = {"cupo_cobrado": {"guest": marked, "charged_at": charged_at}}
    mid = uuid.uuid4()
    with engine.begin() as conn:
        owner = identity.current(conn, contact) or contact  # su conversación pudo juntarse con otra durante el envío
        conn.execute(insert(messages).values(id=mid, tenant_id=channel.tenant_id, channel_id=channel.id, contact_id=owner.id, direction="OUT",
                                             provider_message_id=provider_id, kind=kind, body={**redact(payload), **survey, **charged}, status="SENT",
                                             sender="AGENT" if agent_user_id else "BOT", agent_user_id=agent_user_id))
    if (channel.id, provider_id) in list(EARLY_FAILED):  # Meta avisó antes de que se guardara
        try:
            report_failed(channel, provider_id)
        except Exception as e:  # noqa: BLE001 · el mensaje ya salió: lanzar aquí lo mandaría otra vez
            log.warning("no se pudo avisar al core-api de un mensaje no entregado: %s", type(e).__name__)
    return mid
