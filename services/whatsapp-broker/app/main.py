"""Broker de WhatsApp (SRS §1.1) · Meta Cloud API y bot RAG dual-role (SRS §3, §6 Fase 3).

Esqueleto: se construye en la Fase 3 (Sprints 9-11). Ya aplica la capa 3 de módulos (DEC 06/11/2026): un trabajo
firmado por core-api sin el módulo WHATSAPP_* del tenant se rechaza aunque la firma sea válida.
"""
import hashlib
import hmac
import json
import os
import time

from fastapi import FastAPI, Header, HTTPException, Request

INTERNAL_SECRET = os.environ.get("INTERNAL_SECRET", "")
# SRS §3 dual-role: leads (comercial) e invitados (RSVP)
MODULE_BY_KIND = {"COMMERCIAL": "WHATSAPP_COMERCIAL", "GUESTS": "WHATSAPP_INVITADOS"}

app = FastAPI(title="Salón Studio · WhatsApp Broker", version="0.0.0")


@app.get("/health")
def health():
    return {"status": "ok", "fase": "Fase 3 (SRS §6)"}


def _verify(body: bytes, signature: str | None) -> bool:
    if len(INTERNAL_SECRET) < 32 or not signature:
        return False
    return hmac.compare_digest(hmac.new(INTERNAL_SECRET.encode(), body, hashlib.sha256).hexdigest(), signature)


@app.post("/internal/jobs", include_in_schema=False)
async def internal_job(request: Request, x_signature: str | None = Header(default=None)):
    raw = await request.body()
    if not _verify(raw, x_signature):
        raise HTTPException(401, "Firma inválida")
    job = json.loads(raw)
    if job.get("exp", 0) < time.time():
        raise HTTPException(403, {"code": "EXPIRED", "message": "El trabajo venció"})
    module = MODULE_BY_KIND.get(job.get("kind"))
    if module is None:
        raise HTTPException(422, "Tipo de trabajo desconocido")
    if module not in job.get("modules", []):
        raise HTTPException(403, {"code": "MODULE_NOT_ENABLED", "module": module, "message": f"El tenant no tiene el módulo {module}"})
    raise HTTPException(501, "Se implementa en la Fase 3 (SRS §6)")
