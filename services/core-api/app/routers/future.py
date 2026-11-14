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
    description=("P-38 (aprobada 14/11/2026): lo atiende **whatsapp-broker** en esta misma ruta (el proxy de producción la "
                 "manda ahí). Verifica `X-Hub-Signature-256` sobre el cuerpo crudo y es idempotente por `message_id`. "
                 "El GET de alta de Meta responde `hub.challenge`."),
    responses={200: {"description": "Recibido (lo responde el broker)"}, 401: {"description": "Firma inválida"},
               501: {"description": "Llegó al core-api: el proxy no lo envió al broker"}},
)
def whatsapp_webhook():
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "Este webhook lo atiende whatsapp-broker (P-38)")
