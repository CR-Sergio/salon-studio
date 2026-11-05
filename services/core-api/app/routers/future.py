"""Endpoints obligatorios del SRS §5 que pertenecen a fases posteriores (SRS §6).

Se declaran con su contrato para que el OpenAPI esté completo y responden 501
hasta su fase (decisión técnica aprobada en DEC).
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Module, UsageKind, User
from app.modules import check_quota, require_module
from app.schemas import RenderDecorationIn

ai_module = require_module(Module.AMBIENTACION_IA)  # DEC 06/11/2026: capa 1 (backend)

router = APIRouter(prefix="/api/v1")


def _pending(phase: str):
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, f"Se implementa en la {phase} (SRS §6)")


@router.post(
    "/locations/{id}/photos",
    tags=["Ambientación IA"],
    summary="Sube foto del área del salón y genera mapas de profundidad (Depth-Map)",
    status_code=status.HTTP_201_CREATED,
    responses={501: {"description": "Fase 2"}},
    dependencies=[Depends(ai_module)],
)
def upload_location_photo(id: uuid.UUID):
    _pending("Fase 2")


@router.post(
    "/ai/render-decoration",
    tags=["Ambientación IA"],
    summary="Genera render fotorrealista de ambientación combinando foto del salón e insumos decorativos",
    responses={501: {"description": "Sprint 6"}, 429: {"description": "Límite mensual de renders del plan (P-32)"}},
)
def render_decoration(body: RenderDecorationIn, user: User = Depends(ai_module), db: Session = Depends(get_db)):
    check_quota(db, user.tenant_id, UsageKind.RENDER)  # P-32: el límite ya protege antes de que exista el render
    _pending("Fase 2 · Sprint 6")


@router.post(
    "/webhooks/whatsapp",
    tags=["WhatsApp"],
    summary="Receptor unificado WhatsApp (Muestra renders a leads + soporte RSVP invitados)",
    responses={501: {"description": "Fase 3"}},
)
def whatsapp_webhook():
    _pending("Fase 3")
