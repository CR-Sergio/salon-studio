"""Broker de WhatsApp (SRS §1.1) · Meta Cloud API y bot RAG dual-role (SRS §3, §6 Fase 3).

Solo esqueleto: se construye en la Fase 3 (Sprints 9-11).
"""
from fastapi import FastAPI

app = FastAPI(title="Salón Studio · WhatsApp Broker", version="0.0.0")


@app.get("/health")
def health():
    return {"status": "ok", "fase": "Fase 3 (SRS §6)"}
