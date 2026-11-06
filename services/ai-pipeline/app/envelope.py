"""Mensajes firmados entre core-api y ai-pipeline (HMAC-SHA256 con INTERNAL_SECRET) y capa 3 de módulos (DEC 06/11/2026)."""
import hashlib
import hmac
import json
import os
import time

INTERNAL_SECRET = os.environ.get("INTERNAL_SECRET", "")
AI_MODULE = "AMBIENTACION_IA"
TENANT_KINDS = {"PREPROCESS", "RENDER_PREVIEW", "RENDER_HIGH", "EMBED_ITEM"}  # trabajos de un salón: exigen el módulo
PLATFORM_KINDS = {"TEST", "BENCHMARK"}  # trabajos del panel del super admin


class Rejected(Exception):
    """El trabajo no se ejecuta (firma, vencimiento o módulo)."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def sign(body: bytes) -> str:
    return hmac.new(INTERNAL_SECRET.encode(), body, hashlib.sha256).hexdigest()


def verify(body: bytes, signature: str | None) -> bool:
    return bool(signature) and len(INTERNAL_SECRET) >= 32 and hmac.compare_digest(sign(body), signature)


def open_message(raw: bytes) -> dict:
    """Valida un mensaje de la cola y devuelve el trabajo. Lanza Rejected si no se debe ejecutar."""
    try:
        msg = json.loads(raw)
        body = msg["body"].encode()
    except (ValueError, KeyError, TypeError):
        raise Rejected("BAD_MESSAGE", "Mensaje mal formado")
    if not verify(body, msg.get("signature")):
        raise Rejected("BAD_SIGNATURE", "Firma inválida")
    job = json.loads(body)
    if job.get("exp", 0) < time.time():
        raise Rejected("EXPIRED", "El trabajo venció en la cola")
    check_module(job)
    return job


def check_module(job: dict) -> None:
    """Capa 3: el microservicio rechaza trabajos de tenants sin el módulo, aunque core-api ya lo haya revisado."""
    kind = job.get("kind")
    if kind in TENANT_KINDS:
        if job.get("scope") != "TENANT" or AI_MODULE not in job.get("modules", []):
            raise Rejected("MODULE_NOT_ENABLED", "El tenant no tiene el módulo AMBIENTACION_IA")
    elif kind in PLATFORM_KINDS:
        if job.get("scope") != "PLATFORM":
            raise Rejected("FORBIDDEN", "Trabajo exclusivo del panel de la plataforma")
    else:
        raise Rejected("UNKNOWN_KIND", f"Tipo de trabajo desconocido: {kind}")
