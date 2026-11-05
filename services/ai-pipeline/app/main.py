"""Pipeline de Inferencia IA en GPU (SRS §1.1, §2.3): Python + FastAPI + ControlNet + Stable Diffusion XL.

Etapas del SRS §2.3: Depth-Map → Grounding DINO/SAM → Embedding Match → ControlNet Depth + IP-Adapter → Upscaling 2K/4K.
Sprint 5: pasos 1 y 2 (pre-proceso al subir una foto), proveedores LOCAL / CLOUD_RUNPOD y worker de la cola.
"""
import json
import logging
import os
import threading
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request

from app import envelope, providers, worker

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    stop = threading.Event()
    if os.environ.get("AI_WORKER", "1") == "1":
        threading.Thread(target=worker.loop, args=(stop,), daemon=True, name="ai-worker").start()
    yield
    stop.set()


app = FastAPI(title="Salón Studio · AI Rendering Pipeline", version="0.5.0", lifespan=lifespan)


@app.get("/health")
def health():
    from app.pipeline.gpu import gpu_info

    return {"status": "ok", **gpu_info()}


@app.post("/internal/health", include_in_schema=False)
async def providers_health(request: Request, x_signature: str | None = Header(default=None)):
    """Estado de cada proveedor para el panel del super admin (mensaje firmado por core-api)."""
    raw = await request.body()
    if not envelope.verify(raw, x_signature):
        raise HTTPException(401, "Firma inválida")
    out = []
    for entry in json.loads(raw)["providers"]:
        try:
            out.append({"name": entry["name"], **providers.build(entry).health()})
        except providers.ProviderUnavailable as exc:
            out.append({"name": entry["name"], "online": False, "error": str(exc)})
    return {"providers": out}


@app.post("/internal/preprocess", status_code=202, include_in_schema=False)
async def preprocess(request: Request, background: BackgroundTasks):
    """Plan Fase 2 · Sprint 5: profundidad y máscaras. Acepta el mismo mensaje firmado de la cola (para llamadas
    directas); lo normal es que llegue por Redis al worker. Valida firma, vencimiento y módulo antes de aceptarlo."""
    raw = await request.body()
    try:
        job = envelope.open_message(raw)
    except envelope.Rejected as exc:
        raise HTTPException(401 if exc.code == "BAD_SIGNATURE" else 403, {"code": exc.code, "message": str(exc)})
    if job["kind"] != "PREPROCESS":
        raise HTTPException(422, "Solo trabajos PREPROCESS")
    background.add_task(worker.handle, raw)
    return {"accepted": job["job_id"]}
