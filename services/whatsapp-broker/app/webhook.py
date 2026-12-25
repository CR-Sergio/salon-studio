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

from app import core_client, identity
from app.config import CONTACT_MESSAGES_PER_MINUTE, MAX_WEBHOOK_BYTES, WHATSAPP_SIMULATOR
from app.crypto import decrypt
from app.db import channels, engine, messages
from app.identity import Sender

log = logging.getLogger("broker.webhook")
OUT_STATUS = {"sent": "SENT", "delivered": "DELIVERED", "read": "READ", "failed": "FAILED"}
PASSED = {"SENT": ("DELIVERED", "READ", "FAILED"), "DELIVERED": ("READ",)}  # Meta no garantiza el orden: un aviso atrasado no retrocede el mensaje


class Rejected(Exception):
    def __init__(self, status: int, detail: str):
        self.status, self.detail = status, detail


_seen: dict[tuple[str, str], deque] = defaultdict(deque)
_rate_lock = threading.Lock()


def _within_rate(channel_id: str, sender: str) -> bool:
    """shortcut: contador en memoria del proceso; con varias réplicas del broker, pasarlo a Redis."""
    now = time.monotonic()
    with _rate_lock:
        q = _seen[(channel_id, sender)]
        while q and q[0] <= now - 60:
            q.popleft()
        if len(q) >= CONTACT_MESSAGES_PER_MINUTE:
            return False
        q.append(now)
        return True


def e164(wa_id: str | None) -> str | None:
    """Meta entrega los móviles de México con el "1" que se eliminó en 2019 (52 1 + 10 dígitos). None si no hay teléfono."""
    digits = re.sub(r"\D", "", wa_id or "")
    if digits.startswith("521") and len(digits) == 13:
        digits = "52" + digits[3:]
    return f"+{digits}" if digits else None


def mask(sender: str) -> str:
    return f"{sender[:4]}…{sender[-2:]}" if len(sender) > 6 else "…"


def _profiles(value: dict) -> dict[str, dict]:
    """Los `contacts` del webhook por teléfono y por identificador: cada mensaje trae uno, el otro o los dos."""
    return {key: c for c in value.get("contacts", []) for key in (c.get("wa_id"), c.get("user_id")) if key}


def _sender(msg: dict, profile: dict) -> Sender | None:
    phone, user_id = e164(str(msg.get("from") or profile.get("wa_id") or "")), msg.get("from_user_id") or profile.get("user_id")
    if not phone and not user_id:
        return None
    names = profile.get("profile", {})
    return Sender(phone, user_id, names.get("name") or names.get("username"))


NEW_USER_ID = re.compile(r"changed from (\S+) to (\S+)$")


def _changed_user_ids(value: dict) -> list[tuple[str, str]]:
    """Meta le cambió el identificador a alguien (por ejemplo, al cambiar de número): webhook `user_id_update` o mensaje de sistema."""
    updates = [u.get("user_id") or {} for u in value.get("user_id_update", [])]
    pairs = [(u["previous"], u["current"]) for u in updates if u.get("previous") and u.get("current")]
    for msg in value.get("messages", []):
        system = msg.get("system") or {}
        found = NEW_USER_ID.search(str(system.get("body", "")).strip()) if system.get("type") == "user_changed_user_id" else None
        if found and found.group(2) == system.get("user_id"):
            pairs.append((found.group(1), found.group(2)))
    return pairs


def _channel_for(payload: dict):
    try:
        pnid = payload["entry"][0]["changes"][0]["value"]["metadata"]["phone_number_id"]
    except (KeyError, IndexError, TypeError):
        raise Rejected(400, "Formato de webhook desconocido")
    with engine.connect() as conn:
        channel = conn.execute(select(channels).where(channels.c.phone_number_id == _storable(str(pnid)), channels.c.enabled.is_(True))).first()
    if channel is not None and channel.provider == "SIMULATOR" and not WHATSAPP_SIMULATOR:
        return None  # un canal simulado nunca se atiende con el simulador apagado
    return channel


def _verify(channel, raw: bytes, signature: str | None) -> None:
    secret = decrypt(channel.credentials_encrypted).get("app_secret", "")
    expected = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    if not secret or not signature or not hmac.compare_digest(expected.encode(), signature.encode()):
        raise Rejected(401, "Firma inválida")


def _storable(node):
    """Sin lo que PostgreSQL no guarda (NUL y medios caracteres sueltos): un solo mensaje así perdería el lote entero en cada reintento."""
    if isinstance(node, str):
        return node.replace("\x00", "").encode("utf-8", "ignore").decode()
    if isinstance(node, list):
        return [_storable(n) for n in node]
    return {_storable(k): _storable(v) for k, v in node.items()} if isinstance(node, dict) else node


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
    caption = str(msg[kind].get("caption") or "")[:4096] if kind in ("image", "video", "document") else ""
    return kind[:20] or "unknown", {"unsupported": kind, **({"text": caption} if caption else {})}


def _report_failed_guests(channel, payload: dict) -> None:
    """Invitación o pase que Meta aceptó y luego no entregó (DECISIONES «Envío que Meta rechaza»). El core-api se entera
    antes de marcarlo FAILED: si no contesta, Meta reintenta el aviso; si se repite, el core-api no lo cuenta dos veces."""
    failed = [st.get("id") for entry in payload.get("entry", []) for change in entry.get("changes", [])
              if change.get("value", {}).get("metadata", {}).get("phone_number_id") == channel.phone_number_id
              for st in change["value"].get("statuses", []) if st.get("status") == "failed"]
    for pmid in failed:
        mine = (messages.c.channel_id == channel.id, messages.c.direction == "OUT", messages.c.provider_message_id == pmid,
                messages.c.status == "SENT")
        with engine.connect() as conn:
            body = conn.scalar(select(messages.c.body).where(*mine))
        if body and "cupo_cobrado" in body:
            core_client.send_failed(str(channel.tenant_id), body["cupo_cobrado"]["guest"], body["cupo_cobrado"]["charged_at"], pmid)
            with engine.begin() as conn:
                conn.execute(update(messages).where(*mine).values(status="FAILED"))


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
    payload = _storable(payload)
    _report_failed_guests(channel, payload)
    new_ids: list[str] = []
    now = datetime.now(timezone.utc)
    with engine.begin() as conn:
        for entry in payload.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                if value.get("metadata", {}).get("phone_number_id") != channel.phone_number_id:
                    continue  # un solo canal por firma
                identity.lock(conn, channel)
                for previous, current in _changed_user_ids(value):
                    identity.rename(conn, channel, previous, current)
                profiles = _profiles(value)
                for msg in value.get("messages", []):
                    if msg.get("type") in ("system", "reaction"):  # un aviso de Meta o un pulgar: nada que contestar
                        continue
                    sender = _sender(msg, profiles.get(msg.get("from") or msg.get("from_user_id"), {}))
                    pmid = str(msg.get("id", ""))[:200] or None
                    if sender is None:
                        log.warning("mensaje sin teléfono ni identificador del cliente: se ignora")
                        continue
                    if pmid and conn.scalar(select(messages.c.id).where(messages.c.channel_id == channel.id,
                                                                        messages.c.provider_message_id == pmid)):
                        continue  # reintento de Meta: ya se guardó y no cuenta para el límite del contacto
                    key = sender.user_id or sender.phone
                    if not _within_rate(str(channel.id), key):
                        log.warning("contacto %s pasó el límite de mensajes por minuto: se ignora", mask(key))
                        continue
                    contact_id = identity.contact_for(conn, channel, sender, now, replies_to=(msg.get("context") or {}).get("id"))
                    kind, body = _parse(msg)
                    mid = conn.execute(pg_insert(messages).values(
                        id=uuid.uuid4(), tenant_id=channel.tenant_id, channel_id=channel.id, contact_id=contact_id, direction="IN", sender="CONTACT",
                        provider_message_id=pmid, kind=kind, body=body, status="QUEUED",
                    ).on_conflict_do_nothing(index_elements=["channel_id", "provider_message_id"],
                                             index_where=messages.c.provider_message_id.is_not(None)).returning(messages.c.id)).scalar()
                    if mid:
                        new_ids.append(str(mid))
                if value.get("statuses"):  # aquí Meta junta el teléfono al que se escribió con el identificador de esa persona
                    for c in value.get("contacts", []):
                        if e164(c.get("wa_id")) and c.get("user_id"):
                            identity.find(conn, channel, Sender(e164(c["wa_id"]), c["user_id"]), wrote=False)
                for st in value.get("statuses", []):
                    status = OUT_STATUS.get(st.get("status"))
                    if status:
                        conn.execute(update(messages).where(messages.c.channel_id == channel.id, messages.c.direction == "OUT",
                                                            messages.c.provider_message_id == st.get("id"),
                                                            messages.c.status.not_in(PASSED.get(status, ()))).values(status=status))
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
