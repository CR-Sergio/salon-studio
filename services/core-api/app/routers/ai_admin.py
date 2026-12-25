"""Panel "Procesamiento IA" del PLATFORM_OWNER (DEC 06/11/2026, P-22) + resultados internos de ai-pipeline."""
import json
import math
import os
import uuid

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import ai, clock
from app.db import get_db
from app.models import AiJob, AiJobKind, AiJobStatus, AiProvider, AiProviderChange, Tenant, User
from app.schemas import PlainText
from app.security import platform_owner

router = APIRouter(prefix="/api/v1/platform/ai", tags=["Plataforma · Procesamiento IA"])
internal = APIRouter(prefix="/api/v1/internal", include_in_schema=False)
AI_PIPELINE_URL = os.environ.get("AI_PIPELINE_URL", "http://ai-pipeline:8001")
PREVIEW_TARGET_MS = 4000  # SRS §2.4 · Op §4


def log_change(db: Session, user: User | None, scope: str, before, after) -> None:
    db.add(AiProviderChange(user_id=user.id if user else None, scope=scope,
                            from_value=None if before is None else str(getattr(before, "value", before)),
                            to_value=None if after is None else str(getattr(after, "value", after))))


def require_tested(db: Session, provider: AiProvider) -> None:
    if not ai.is_tested(ai.get_config(db, provider)):
        raise HTTPException(status.HTTP_409_CONFLICT, {"code": "PROVIDER_NOT_TESTED",
                                                       "message": "Primero pasa la prueba de conexión de ese proveedor."})


def percentile(values: list[int], p: float) -> int | None:
    if not values:
        return None
    s = sorted(values)
    return s[max(0, math.ceil(p / 100 * len(s)) - 1)]  # rango más cercano


def metrics(db: Session) -> list[dict]:
    rows = db.execute(select(AiJob.provider_used, AiJob.kind, AiJob.duration_ms)
                      .where(AiJob.status == AiJobStatus.DONE, AiJob.duration_ms.is_not(None), AiJob.kind != AiJobKind.BENCHMARK)
                      .order_by(AiJob.created_at.desc()).limit(2000)).all()
    groups: dict[tuple, list[int]] = {}
    for provider, kind, ms in rows:
        groups.setdefault((provider.value, kind.value), []).append(ms)
    return [{"provider": p, "kind": k, "count": len(v), "avg_ms": round(sum(v) / len(v)), "p50_ms": percentile(v, 50), "p95_ms": percentile(v, 95)}
            for (p, k), v in sorted(groups.items())]


def job_out(j: AiJob) -> dict:
    return {"id": j.id, "kind": j.kind, "status": j.status, "provider": j.provider, "provider_used": j.provider_used,
            "duration_ms": j.duration_ms, "result": j.result, "error": j.error, "created_at": j.created_at, "finished_at": j.finished_at}


@router.get("", summary="Proveedor activo, credenciales enmascaradas, pruebas, métricas e historial")
def overview(_: User = Depends(platform_owner), db: Session = Depends(get_db)):
    s = ai.get_settings(db)
    providers = []
    for p in AiProvider:
        c = ai.get_config(db, p)
        providers.append({
            "name": p, "requires_credentials": p != AiProvider.LOCAL, "configured": p == AiProvider.LOCAL or bool(c.credentials_encrypted),
            "credentials_hint": c.credentials_hint,  # nunca la llave completa
            "tested": ai.is_tested(c), "last_test": {"at": c.last_test_at, "ok": c.last_test_ok, "detail": c.last_test_detail},
        })
    history = db.scalars(select(AiProviderChange).order_by(AiProviderChange.created_at.desc()).limit(50)).all()
    users = {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_({h.user_id for h in history if h.user_id})))}
    db.commit()
    return {
        "active_provider": s.active_provider, "fallback_enabled": s.fallback_enabled, "providers": providers,
        "metrics": metrics(db), "preview_target_ms": PREVIEW_TARGET_MS,
        "history": [{"at": h.created_at, "user": users.get(h.user_id), "scope": h.scope, "from": h.from_value, "to": h.to_value} for h in history],
        "llm": llm_out(s),
    }


# ---------- P-40 (Sprint 10): modelo de lenguaje del bot de WhatsApp ----------
def llm_out(s) -> dict:
    return {"provider": s.llm_provider, "cloud_url": s.llm_cloud_url, "cloud_model": s.llm_cloud_model,
            "credentials_hint": s.llm_credentials_hint, "last_test_ok": s.llm_last_test_ok, "last_test_detail": s.llm_last_test_detail}


class LlmCloudIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    url: str = Field(max_length=300, pattern=r"^https://[A-Za-z0-9.-]+(:\d+)?(/[A-Za-z0-9._~/-]*)?$")  # solo https
    model: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9._:/@-]+$")
    api_key: PlainText = Field(min_length=20, max_length=300)


@router.put("/llm/cloud", summary="Guarda (cifrada) la conexión a un modelo en la nube compatible con OpenAI; hay que volver a probar")
def set_llm_cloud(body: LlmCloudIn, user: User = Depends(platform_owner), db: Session = Depends(get_db)):
    s = ai.get_settings(db)
    s.llm_cloud_url, s.llm_cloud_model = body.url.rstrip("/"), body.model
    s.llm_credentials_encrypted = ai.encrypt({"api_key": body.api_key})
    s.llm_credentials_hint = f"llave {ai.mask(body.api_key)}"
    s.llm_last_test_ok, s.llm_last_test_detail = None, None
    if s.llm_provider == "CLOUD":  # conexión nueva sin probar: el bot vuelve al modelo local
        log_change(db, user, "LLM", "CLOUD", "LOCAL")
        s.llm_provider = "LOCAL"
    log_change(db, user, "CREDENTIALS:LLM_CLOUD", None, "actualizadas")
    db.commit()
    return llm_out(s)


class LlmProviderIn(BaseModel):
    provider: str = Field(pattern=r"^(LOCAL|CLOUD)$")


@router.post("/llm/test", summary="Probar: una respuesta corta del modelo (LOCAL = Ollama; CLOUD = la conexión guardada)")
def test_llm(body: LlmProviderIn, _: User = Depends(platform_owner), db: Session = Depends(get_db)):
    from app.routers.whatsapp import _signed_post  # el broker es quien habla con el modelo
    s = ai.get_settings(db)
    if body.provider == "CLOUD" and not s.llm_credentials_encrypted:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Primero guarda la conexión de la nube")
    tested = s.llm_credentials_encrypted
    try:
        r = _signed_post("/internal/llm/test", {"provider": body.provider}, timeout=150)
        result = r.json() if r.status_code == 200 else {"ok": False, "detail": f"El broker respondió {r.status_code}"}
    except HTTPException as e:
        result = {"ok": False, "detail": str(e.detail)}
    if body.provider == "CLOUD":
        db.refresh(s, with_for_update=True)
        if s.llm_credentials_encrypted != tested:
            raise HTTPException(status.HTTP_409_CONFLICT, "La conexión cambió mientras se probaba. Vuelve a probarla.")
        s.llm_last_test_ok, s.llm_last_test_detail = bool(result.get("ok")), str(result.get("detail", ""))[:300]
    db.commit()
    return {"provider": body.provider, "ok": bool(result.get("ok")), "detail": str(result.get("detail", ""))[:300]}


@router.put("/llm/active", summary="Modelo del bot: LOCAL (Ollama en la GPU/CPU del servidor) o CLOUD (exige prueba exitosa)")
def set_llm_active(body: LlmProviderIn, user: User = Depends(platform_owner), db: Session = Depends(get_db)):
    s = ai.get_settings(db)
    if body.provider == "CLOUD" and not s.llm_last_test_ok:
        raise HTTPException(status.HTTP_409_CONFLICT, {"code": "PROVIDER_NOT_TESTED", "message": "Primero pasa la prueba del modelo en la nube."})
    if s.llm_provider != body.provider:
        log_change(db, user, "LLM", s.llm_provider, body.provider)
        s.llm_provider = body.provider
    db.commit()
    return llm_out(s)


class ActiveIn(BaseModel):
    provider: AiProvider


@router.put("/active", summary="Cambia el proveedor activo global (en caliente; exige prueba de conexión)")
def set_active(body: ActiveIn, user: User = Depends(platform_owner), db: Session = Depends(get_db)):
    require_tested(db, body.provider)
    s = ai.get_settings(db)
    if s.active_provider != body.provider:
        log_change(db, user, "GLOBAL", s.active_provider, body.provider)
        s.active_provider = body.provider
    db.commit()
    return {"active_provider": s.active_provider}


class FallbackIn(BaseModel):
    enabled: bool


@router.put("/fallback", summary="Respaldo automático: si el activo falla, usar el otro (si ya pasó su prueba)")
def set_fallback(body: FallbackIn, user: User = Depends(platform_owner), db: Session = Depends(get_db)):
    s = ai.get_settings(db)
    if s.fallback_enabled != body.enabled:
        log_change(db, user, "FALLBACK", s.fallback_enabled, body.enabled)
        s.fallback_enabled = body.enabled
    db.commit()
    return {"fallback_enabled": s.fallback_enabled}


class RunPodCredentials(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    api_key: PlainText = Field(min_length=10, max_length=200)
    endpoint_id: str = Field(min_length=3, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")


@router.put("/providers/CLOUD_RUNPOD/credentials", summary="Guarda (cifradas) las credenciales de RunPod; hay que volver a probar")
def set_runpod_credentials(body: RunPodCredentials, user: User = Depends(platform_owner), db: Session = Depends(get_db)):
    c = ai.get_config(db, AiProvider.CLOUD_RUNPOD)
    c.credentials_encrypted = ai.encrypt(body.model_dump())
    c.credentials_hint = f"llave {ai.mask(body.api_key)} · endpoint {body.endpoint_id}"
    c.credentials_version += 1  # la prueba anterior ya no vale
    c.last_test_at, c.last_test_ok, c.last_test_detail = None, None, None
    s = ai.get_settings(db)
    was_active = s.active_provider == AiProvider.CLOUD_RUNPOD
    if was_active:
        s.active_provider = AiProvider.LOCAL
    for tenant in db.scalars(select(Tenant).where(Tenant.ai_provider_override == AiProvider.CLOUD_RUNPOD)):
        tenant_override(db, user, tenant, None)
    log_change(db, user, "CREDENTIALS:CLOUD_RUNPOD", AiProvider.CLOUD_RUNPOD if was_active else None,
               "actualizadas: vuelve a LOCAL" if was_active else "actualizadas")
    db.commit()
    return {"credentials_hint": c.credentials_hint, "tested": False}


@router.post("/providers/{provider}/test", status_code=status.HTTP_202_ACCEPTED, summary="Probar conexión: inferencia pequeña en ese proveedor")
def test_provider(provider: AiProvider, _: User = Depends(platform_owner), db: Session = Depends(get_db)):
    c = ai.get_config(db, provider)
    if provider != AiProvider.LOCAL and not c.credentials_encrypted:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Primero guarda las credenciales de la nube")
    job = ai.submit(db, AiJobKind.TEST, {"credentials_version": c.credentials_version}, provider=provider)
    db.commit()
    return job_out(job)


class BenchmarkIn(BaseModel):
    provider: AiProvider | None = None  # por defecto, el activo
    n: int = Field(default=50, ge=1, le=200)


@router.post("/benchmark", status_code=status.HTTP_202_ACCEPTED, summary="Benchmark del plan de la Fase 2 (§3): n renders y su p95 contra < 4.0 s")
def benchmark(body: BenchmarkIn, _: User = Depends(platform_owner), db: Session = Depends(get_db)):
    provider = body.provider or ai.get_settings(db).active_provider
    require_tested(db, provider)
    job = ai.submit(db, AiJobKind.BENCHMARK, {"n": body.n, "target_ms": PREVIEW_TARGET_MS}, provider=provider)
    db.commit()
    return job_out(job)


@router.get("/jobs/{job_id}", summary="Estado de un trabajo de IA (prueba, benchmark, pre-proceso)")
def get_job(job_id: uuid.UUID, _: User = Depends(platform_owner), db: Session = Depends(get_db)):
    job = db.get(AiJob, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Trabajo no encontrado")
    return job_out(job)


@router.get("/status", summary="Estado en vivo de cada proveedor (en línea, GPU, VRAM), consultado a ai-pipeline")
def provider_status(_: User = Depends(platform_owner), db: Session = Depends(get_db)):
    body = json.dumps({"providers": [ai.provider_entry(db, p) for p in AiProvider]}).encode()
    try:
        r = httpx.post(f"{AI_PIPELINE_URL}/internal/health", content=body, headers={"X-Signature": ai.sign(body)}, timeout=10)
        r.raise_for_status()
        return r.json()
    except httpx.HTTPError:
        return {"providers": [{"name": p.value, "online": False, "error": "ai-pipeline no responde"} for p in AiProvider]}


# ---------- resultados que reporta ai-pipeline (firmados) ----------
class JobResult(BaseModel):
    job_id: uuid.UUID  # dentro del cuerpo firmado: una firma no sirve para otro trabajo
    status: AiJobStatus
    provider_used: AiProvider | None = None
    duration_ms: int | None = Field(default=None, ge=0)
    result: dict | None = None
    error: str | None = Field(default=None, max_length=2000)


RESULT_HANDLERS: dict[AiJobKind, callable] = {}  # efecto de cada tipo de trabajo (p. ej. PREPROCESS → foto)


def _apply_test(db: Session, job: AiJob) -> None:
    c = ai.get_config(db, job.provider)
    c.last_test_at, c.last_test_ok = clock.now_utc(), job.status == AiJobStatus.DONE
    c.last_test_detail = {"gpu": (job.result or {}).get("gpu"), "vram_mb": (job.result or {}).get("vram_mb"),
                          "duration_ms": job.duration_ms, "error": job.error}
    # la prueba vale para las credenciales con que se lanzó (guardadas al encolar, no lo que diga el callback)
    c.tested_version = (job.payload or {}).get("credentials_version") if c.last_test_ok else None


RESULT_HANDLERS[AiJobKind.TEST] = _apply_test


async def signed_result(request: Request, x_signature: str | None = Header(default=None)) -> JobResult:
    raw = await request.body()
    if not ai.verify(raw, x_signature):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Firma inválida")
    return JobResult.model_validate_json(raw)


@internal.post("/ai-jobs/{job_id}/result")
def job_result(job_id: uuid.UUID, body: JobResult = Depends(signed_result), db: Session = Depends(get_db)):
    if body.job_id != job_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "El resultado no corresponde a este trabajo")
    job = db.get(AiJob, job_id, with_for_update=True)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Trabajo no encontrado")
    if job.status not in (AiJobStatus.QUEUED, AiJobStatus.RUNNING):
        raise HTTPException(status.HTTP_409_CONFLICT, "El trabajo ya terminó")  # sin repeticiones de un callback viejo
    job.status, job.provider_used, job.duration_ms = body.status, body.provider_used or job.provider, body.duration_ms
    job.result, job.error = body.result, body.error
    if body.status in (AiJobStatus.DONE, AiJobStatus.FAILED):
        job.finished_at = clock.now_utc()
        handler = RESULT_HANDLERS.get(job.kind)
        if handler:
            handler(db, job)
    db.commit()
    return {"ok": True}


def tenant_override(db: Session, user: User, tenant, provider: AiProvider | None) -> None:
    """Forzar un proveedor para un tenant (p. ej. cliente premium en la nube). None = usar el global."""
    if provider is not None:
        require_tested(db, provider)
    if tenant.ai_provider_override != provider:
        log_change(db, user, f"TENANT:{tenant.name}", tenant.ai_provider_override or "GLOBAL", provider or "GLOBAL")
        tenant.ai_provider_override = provider

