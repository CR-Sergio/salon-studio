"""Llamadas firmadas al core-api (dueño de los datos de negocio, PLAN_FASE3 §1). Mismo HMAC que ai-pipeline."""
import hashlib
import hmac
import json
import time

import httpx

from app.config import CORE_API_INTERNAL_URL, INTERNAL_SECRET


class SendBlocked(Exception):
    """El core-api no autorizó el envío: módulo apagado (403) o límite del plan (429). No se reintenta.
    `str(e)` es el código y `message`, lo que explica el core-api."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(code)
        self.message = message


def sign(raw: bytes) -> str:
    if len(INTERNAL_SECRET) < 32:
        raise RuntimeError("Falta INTERNAL_SECRET (32+ caracteres)")
    return hmac.new(INTERNAL_SECRET.encode(), raw, hashlib.sha256).hexdigest()


def verify(raw: bytes, signature: str | None) -> bool:
    return bool(signature) and len(INTERNAL_SECRET) >= 32 and hmac.compare_digest(sign(raw).encode(), signature.encode())  # bytes: no ASCII → 401, no 500


def _post(path: str, payload: dict) -> httpx.Response:
    raw = json.dumps({**payload, "exp": int(time.time()) + 60}).encode()
    return httpx.post(f"{CORE_API_INTERNAL_URL}/api/v1/internal/whatsapp/{path}", content=raw, timeout=15,
                      headers={"X-Signature": sign(raw), "Content-Type": "application/json"})


def authorize_send(tenant_id: str, kind: str = "COMMERCIAL", guest: dict | None = None) -> str | None:
    """Regresa cuándo se cobró el mensaje. Sprint 11: con kind = GUESTS va `guest = {invitation_id, purpose, qr_code_hash?}` (SPRINT11_DISENO §6.2),
    `{survey_id, purpose}` en la encuesta o `{notice_id, purpose}` en el aviso de cancelación (SPRINT11B_DISENO §5.4)."""
    r = _post("authorize-send", {"tenant_id": tenant_id, "kind": kind, **({"guest": guest} if guest else {})})
    if r.status_code in (403, 429):
        detail = r.json().get("detail", {})
        detail = detail if isinstance(detail, dict) else {}
        raise SendBlocked(detail.get("code", str(r.status_code)), detail.get("message", ""))
    r.raise_for_status()
    return r.json().get("charged_at")


def knowledge(tenant_id: str) -> list[dict]:
    r = _post("knowledge", {"tenant_id": tenant_id})
    r.raise_for_status()
    return r.json()["docs"]


def gpu_busy() -> bool:
    """Si el core-api no responde se asume ocupada: mejor contestar en CPU que tumbar un render."""
    try:
        r = _post("gpu", {})
        r.raise_for_status()
        return bool(r.json()["busy"])
    except httpx.HTTPError:
        return True


def llm_config() -> dict:
    """P-40 (Sprint 10): {provider, url, model, credentials_encrypted}; la llave va cifrada y el broker la descifra."""
    r = _post("llm", {})
    r.raise_for_status()
    return r.json()


def maintenance(path: str) -> dict:
    """Sprint 11b · tick: cancel-notices/due, surveys/due, retention/due y retention/<id>/done (todos los salones)."""
    r = _post(path, {})
    r.raise_for_status()
    return r.json()


def surveys(path: str, tenant_id: str, **body) -> httpx.Response:
    """C05: tap y comment."""
    return _post(f"surveys/{path}", {"tenant_id": tenant_id, **body})


def send_failed(tenant_id: str, guest: dict | None, charged_at: str | None = None, provider_message_id: str | None = None) -> None:
    """El proveedor falló después de authorize-send: el core-api devuelve el mensaje al cupo del mes en que se cobró y borra su marca de enviado."""
    _post("send-failed", {"tenant_id": tenant_id, "charged_at": charged_at, **({"guest": guest} if guest else {}),
                          **({"provider_message_id": provider_message_id} if provider_message_id else {})}).raise_for_status()


def guests(path: str, tenant_id: str, **body) -> httpx.Response:
    """Rutas internas del bot de invitados (Sprint 11): rsvp, notes, context e invitations/<id>/delivery."""
    return _post(f"guests/{path}", {"tenant_id": tenant_id, **body})
