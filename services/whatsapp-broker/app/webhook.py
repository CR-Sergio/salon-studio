"""POST/GET /api/v1/webhooks/whatsapp (SRS §5, P-38): receptor unificado.

Orden de seguridad: tamaño máximo → canal por `phone_number_id` → firma X-Hub-Signature-256 sobre el CUERPO CRUDO con el
App Secret del canal (tiempo constante) → recién entonces se guarda algo. Idempotente: el mismo `message_id` de Meta
se guarda y se procesa una sola vez (índice único). Responde rápido y encola; el bot corre en el worker.
"""
import hashlib
import hmac
import json
import logging
import re
import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.config import CONTACT_MESSAGES_PER_MINUTE, MAX_WEBHOOK_BYTES, WHATSAPP_SIMULATOR
from app.crypto import decrypt
from app.db import channels, contacts, engine, messages

log = logging.getLogger("broker.webhook")
OUT_STATUS = {"sent": "SENT", "delivered": "DELIVERED", "read": "READ", "failed": "FAILED"}


class Rejected(Exception):
    def __init__(self, status: int, detail: str):
        self.status, self.detail = status, detail


_seen: dict[tuple[str, str], deque] = defaultdict(deque)
_rate_lock = threading.Lock()


def _within_rate(channel_id: str, phone: str) -> bool:
    """shortcut: contador en memoria del proceso; con varias réplicas del broker, pasarlo a Redis."""
    now = time.monotonic()
    with _rate_lock:
        q = _seen[(channel_id, phone)]
        while q and q[0] <= now - 60:
            q.popleft()
        if len(q) >= CONTACT_MESSAGES_PER_MINUTE:
            return False
        q.append(now)
        return True


def e164(wa_id: str) -> str:
    """Meta entrega los móviles de México con el "1" que se eliminó en 2019 (52 1 + 10 dígitos)."""
    digits = re.sub(r"\D", "", wa_id)
    if digits.startswith("521") and len(digits) == 13:
        digits = "52" + digits[3:]
    return "+" + digits


def mask(phone: str) -> str:
    return f"{phone[:4]}…{phone[-2:]}" if len(phone) > 6 else "…"


def _channel_for(payload: dict):
    try:
        pnid = payload["entry"][0]["changes"][0]["value"]["metadata"]["phone_number_id"]
    except (KeyError, IndexError, TypeError):
        raise Rejected(400, "Formato de webhook desconocido")
    with engine.connect() as conn:
        channel = conn.execute(select(channels).where(channels.c.phone_number_id == str(pnid), channels.c.enabled.is_(True))).first()
    if channel is not None and channel.provider == "SIMULATOR" and not WHATSAPP_SIMULATOR:
        return None  # un canal simulado nunca se atiende con el simulador apagado
    return channel


def _verify(channel, raw: bytes, signature: str | None) -> None:
    secret = decrypt(channel.credentials_encrypted).get("app_secret", "")
    expected = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    if not secret or not signature or not hmac.compare_digest(expected.encode(), signature.encode()):
        raise Rejected(401, "Firma inválida")


def _parse(msg: dict) -> tuple[str, dict]:
    kind = msg.get("type", "")
    if kind == "text":
        return "text", {"text": str(msg.get("text", {}).get("body", ""))[:4096]}
    if kind == "interactive":
        inter = msg.get("interactive", {})
        reply = inter.get("button_reply") or inter.get("list_reply") or {}
        return "interactive", {"reply": {"id": str(reply.get("id", ""))[:200], "title": str(reply.get("title", ""))[:100]},
                               "text": str(reply.get("title", ""))[:100]}
    if kind == "button":  # respuesta a un botón de plantilla: Sprint 11, el payload dinámico es el toque (rsvp:si:<id>)
        button = msg.get("button", {})
        return "interactive", {"reply": {"id": str(button.get("payload", ""))[:200], "title": str(button.get("text", ""))[:100]},
                               "text": str(button.get("text", ""))[:100]}
    return kind[:20] or "unknown", {"unsupported": kind}


def receive(raw: bytes, signature: str | None) -> list[str]:
    """Valida y guarda. Devuelve los ids de mensajes NUEVOS para encolar (los repetidos no vuelven a entrar)."""
    if len(raw) > MAX_WEBHOOK_BYTES:
        raise Rejected(413, "Mensaje demasiado grande")
    try:
        payload = json.loads(raw)
    except (ValueError, RecursionError):
        raise Rejected(400, "JSON inválido")
    channel = _channel_for(payload)
    if channel is None:  # mismo 401 que una firma mala: no revela qué números están registrados
        raise Rejected(401, "Firma inválida")
    _verify(channel, raw, signature)
    new_ids: list[str] = []
    now = datetime.now(timezone.utc)
    with engine.begin() as conn:
        for entry in payload.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                if value.get("metadata", {}).get("phone_number_id") != channel.phone_number_id:
                    continue  # un solo canal por firma
                names = {c.get("wa_id"): c.get("profile", {}).get("name") for c in value.get("contacts", [])}
                for msg in value.get("messages", []):
                    phone, pmid = e164(str(msg.get("from", ""))), str(msg.get("id", ""))[:200] or None
                    if pmid and conn.scalar(select(messages.c.id).where(messages.c.channel_id == channel.id,
                                                                        messages.c.provider_message_id == pmid)):
                        continue  # reintento de Meta: ya se guardó y no cuenta para el límite del contacto
                    if not _within_rate(str(channel.id), phone):
                        log.warning("contacto %s pasó el límite de mensajes por minuto: se ignora", mask(phone))
                        continue
                    upsert = pg_insert(contacts).values(id=uuid.uuid4(), tenant_id=channel.tenant_id, channel_id=channel.id, phone=phone,
                                                        name=(names.get(msg.get("from")) or None), last_inbound_at=now)
                    contact_id = conn.execute(upsert.on_conflict_do_update(
                        constraint="uq_wa_contacts_channel_phone", set_={"last_inbound_at": now}).returning(contacts.c.id)).scalar()
                    kind, body = _parse(msg)
                    mid = conn.execute(pg_insert(messages).values(
                        id=uuid.uuid4(), tenant_id=channel.tenant_id, channel_id=channel.id, contact_id=contact_id, direction="IN", sender="CONTACT",
                        provider_message_id=pmid, kind=kind, body=body, status="QUEUED",
                    ).on_conflict_do_nothing(index_elements=["channel_id", "provider_message_id"],
                                             index_where=messages.c.provider_message_id.is_not(None)).returning(messages.c.id)).scalar()
                    if mid:
                        new_ids.append(str(mid))
                for st in value.get("statuses", []):
                    status = OUT_STATUS.get(st.get("status"))
                    if status:
                        conn.execute(update(messages).where(messages.c.channel_id == channel.id, messages.c.direction == "OUT",
                                                            messages.c.provider_message_id == st.get("id")).values(status=status))
    return new_ids


def verify_subscription(mode: str | None, token: str | None, challenge: str | None) -> str | None:
    """GET de alta de Meta: si el verify token coincide con el de algún canal activo, se devuelve el challenge."""
    if mode != "subscribe" or not token or not challenge:
        return None
    with engine.connect() as conn:
        rows = conn.execute(select(channels.c.credentials_encrypted).where(channels.c.enabled.is_(True),
                                                                           channels.c.provider == "META_CLOUD")).all()
    for (enc,) in rows:
        try:
            stored = decrypt(enc).get("verify_token", "")
        except Exception:  # noqa: BLE001 · un canal ilegible (llave rotada) no tumba la verificación de los demás
            continue
        if hmac.compare_digest(stored.encode(), token.encode()):
            return challenge
    return None
