"""Procesamiento IA desde el core-api (DEC 06/11/2026, P-22).

El resto del sistema solo llama a `submit(...)`: no sabe qué proveedor ejecuta el trabajo.
- El proveedor se decide al encolar (tenant forzado > global) y queda guardado en el trabajo:
  un cambio en caliente no mueve los trabajos en curso; los nuevos usan el activo.
- Respaldo automático (opcional): el otro proveedor viaja en el trabajo, si ya pasó la prueba de conexión.
- Las credenciales se guardan cifradas (Fernet, llave AI_CREDENTIALS_KEY en .env) y viajan cifradas tal cual
  dentro del mensaje firmado: solo ai-pipeline, que comparte la llave y habla con la nube, las descifra.
"""
import hashlib
import hmac
import json
import os
import time
import uuid
from datetime import timedelta

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app import clock, modules
from app.models import AiJob, AiJobKind, AiJobStatus, AiProvider, AiProviderConfig, AiSettings, Tenant

INTERNAL_SECRET = os.environ.get("INTERNAL_SECRET", "")
AI_CREDENTIALS_KEY = os.environ.get("AI_CREDENTIALS_KEY", "")
REDIS_URL = os.environ.get("REDIS_URL", "redis://127.0.0.1:6379/0")
CORE_API_INTERNAL_URL = os.environ.get("CORE_API_INTERNAL_URL", "http://core-api:8000")
QUEUE = "ai:jobs"
JOB_TTL_SECONDS = 6 * 3600


# ---------- configuración ----------
def _ensure(db: Session, model, **key) -> None:
    """Crea la fila si falta sin chocar con otra sesión que la cree al mismo tiempo."""
    db.execute(pg_insert(model).values(**key).on_conflict_do_nothing())


def get_settings(db: Session) -> AiSettings:
    s = db.get(AiSettings, 1)
    if s is None:
        _ensure(db, AiSettings, id=1, active_provider=AiProvider.LOCAL, fallback_enabled=False)
        s = db.get(AiSettings, 1)
    return s


def get_config(db: Session, provider: AiProvider) -> AiProviderConfig:
    c = db.get(AiProviderConfig, provider)
    if c is None:
        _ensure(db, AiProviderConfig, provider=provider, credentials_version=0)
        c = db.get(AiProviderConfig, provider)
    return c


def is_tested(c: AiProviderConfig) -> bool:
    """Pasó la prueba de conexión con las credenciales que tiene ahora."""
    return bool(c.last_test_ok) and c.tested_version == c.credentials_version


# ---------- credenciales cifradas ----------
def _fernet() -> Fernet:
    if not AI_CREDENTIALS_KEY:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Falta AI_CREDENTIALS_KEY en el .env del servidor")
    return Fernet(AI_CREDENTIALS_KEY.encode())


def encrypt(data: dict) -> str:
    return _fernet().encrypt(json.dumps(data).encode()).decode()


def decrypt(token: str | None) -> dict:
    if not token:
        return {}
    try:
        return json.loads(_fernet().decrypt(token.encode()))
    except InvalidToken:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "No se pudieron descifrar las credenciales (¿cambió AI_CREDENTIALS_KEY?)")


def mask(secret: str) -> str:
    return f"…{secret[-4:]}" if len(secret) >= 20 else "…"  # security-review 12/11/2026: solo los últimos 4


# ---------- mensajes firmados con ai-pipeline / whatsapp-broker ----------
def sign(body: bytes) -> str:
    if len(INTERNAL_SECRET) < 32:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Falta INTERNAL_SECRET (32+ caracteres) en el .env")
    return hmac.new(INTERNAL_SECRET.encode(), body, hashlib.sha256).hexdigest()


def verify(body: bytes, signature: str | None) -> bool:
    return bool(signature) and len(INTERNAL_SECRET) >= 32 and hmac.compare_digest(sign(body).encode(), signature.encode())  # bytes: no ASCII → 401, no 500


# ---------- cola ----------
def push(message: bytes) -> None:
    """Encola hacia ai-pipeline (SRS §2.4: "encola la petición en el microservicio GPU"). Las pruebas la reemplazan."""
    import redis

    redis.Redis.from_url(REDIS_URL, socket_connect_timeout=2).rpush(QUEUE, message)


# ---------- despacho ----------
def provider_entry(db: Session, provider: AiProvider) -> dict:
    """Nunca en claro por la cola: va el token cifrado que ya está en la base."""
    return {"name": provider.value, "credentials": get_config(db, provider).credentials_encrypted}


def resolve(db: Session, tenant_id: uuid.UUID | None) -> tuple[AiProvider, AiProvider | None]:
    """Proveedor del trabajo (forzado del tenant o global) y su respaldo, si está activo y probado."""
    settings = get_settings(db)
    tenant = db.get(Tenant, tenant_id) if tenant_id else None
    primary = (tenant.ai_provider_override if tenant else None) or settings.active_provider
    fallback = None
    if settings.fallback_enabled:
        other = next(p for p in AiProvider if p != primary)
        if is_tested(get_config(db, other)):
            fallback = other
    return primary, fallback


def submit(db: Session, kind: AiJobKind, payload: dict, tenant_id: uuid.UUID | None = None, ref_id: uuid.UUID | None = None,
           provider: AiProvider | None = None) -> AiJob:
    """Crea el trabajo y lo encola. `provider` fuerza uno (prueba de conexión); si no, se resuelve."""
    primary, fallback = (provider, None) if provider else resolve(db, tenant_id)
    job = AiJob(tenant_id=tenant_id, kind=kind, provider=primary, ref_id=ref_id, payload=payload, status=AiJobStatus.QUEUED)
    db.add(job)
    db.flush()
    tenant = db.get(Tenant, tenant_id) if tenant_id else None
    envelope = {
        "job_id": str(job.id), "kind": kind.value, "payload": payload,
        "tenant_id": str(tenant_id) if tenant_id else None,
        "modules": modules.effective(tenant) if tenant else [],  # capa 3: ai-pipeline vuelve a revisar el módulo
        "scope": "TENANT" if tenant else "PLATFORM",
        "provider": provider_entry(db, primary),
        "fallback": provider_entry(db, fallback) if fallback else None,
        "callback_url": f"{CORE_API_INTERNAL_URL}/api/v1/internal/ai-jobs/{job.id}/result",
        "exp": int(time.time()) + JOB_TTL_SECONDS,
    }
    body = json.dumps(envelope).encode()
    try:
        push(json.dumps({"body": body.decode(), "signature": sign(body)}).encode())
    except HTTPException:
        raise
    except Exception:  # Redis caído: el trabajo queda registrado como fallido, nada se pierde en silencio
        job.status, job.error = AiJobStatus.FAILED, "La cola de IA no está disponible"
    return job


def expire(db: Session, ref_id: uuid.UUID, *kinds: AiJobKind) -> AiJob | None:
    """Da por fallido el trabajo de `ref_id` que sigue sin resultado pasada su vigencia, y lo devuelve.
    Toma el mismo candado que el resultado: si este llegó antes no vence nada, y si llega después recibe 409."""
    now = clock.now_utc()
    job = db.scalar(select(AiJob).where(AiJob.ref_id == ref_id, AiJob.kind.in_(kinds),
                                        AiJob.status.in_([AiJobStatus.QUEUED, AiJobStatus.RUNNING]),
                                        AiJob.created_at < now - timedelta(seconds=JOB_TTL_SECONDS)).with_for_update())
    if job is not None:
        job.status, job.error, job.finished_at = AiJobStatus.FAILED, "La IA no respondió a tiempo", now
    return job
