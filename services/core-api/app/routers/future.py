"""Endpoints obligatorios del SRS §5 que pertenecen a fases posteriores (SRS §6).

Se declaran con su contrato para que el OpenAPI esté completo y responden 501
hasta su fase (decisión técnica aprobada en DEC).
"""

from fastapi import APIRouter, HTTPException, status

router = APIRouter(prefix="/api/v1")


def _pending(phase: str):
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, f"Se implementa en la {phase} (SRS §6)")


@router.post(
    "/webhooks/whatsapp",
    tags=["WhatsApp"],
    summary="Receptor unificado WhatsApp (Muestra renders a leads + soporte RSVP invitados)",
    responses={501: {"description": "Fase 3"}},
)
def whatsapp_webhook():
    _pending("Fase 3")
