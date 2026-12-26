"""Mensajes que salen en el tick del broker (SPRINT11B_DISENO §5.4): encuesta C05 y aviso de cancelación a invitados (P-42).

La fila es la fuente de lo pendiente. `sent_at` se escribe al autorizar, bajo candado, así que sale una sola vez; si el
proveedor falla se borra, se devuelve el mensaje al cupo del plan y se espera cada vez más, hasta MAX_ATTEMPTS.
"""
import uuid
from datetime import datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app import clock, modules
from app.models import CancelNotice, Module, SurveyResponse, Tenant, UsageKind

MAX_ATTEMPTS = 5
RETRY_MINUTES = 10  # 10, 20, 40 y 80 min entre intentos
BATCH_PER_TENANT = 50
Outgoing = SurveyResponse | CancelNotice
MODELS: dict[str, type[Outgoing]] = {"survey_id": SurveyResponse, "notice_id": CancelNotice}  # la llave del `guest` de authorize-send


def pending(model: type[Outgoing], now: datetime) -> tuple:
    return (model.sent_at.is_(None), model.skipped_at.is_(None), model.attempts < MAX_ATTEMPTS, or_(model.retry_at.is_(None), model.retry_at <= now))


def due_ids(db: Session, model: type[Outgoing], query, order: tuple, now: datetime):
    """Subconsulta (id, turn) con lo que sale en esta vuelta. Cada salón tiene su propio tope y su turno se alterna con los
    demás: uno sin módulo, sin canal o con cientos de invitados no detiene a los otros."""
    candidates = db.scalars(select(Tenant).where(Tenant.id.in_(select(model.tenant_id).where(*pending(model, now)))))
    enabled = [t.id for t in candidates if Module.WHATSAPP_INVITADOS.value in modules.effective(t)]
    turn = func.row_number().over(partition_by=model.tenant_id, order_by=order).label("turn")
    ranked = query.with_only_columns(model.id, turn).where(*pending(model, now), model.tenant_id.in_(enabled)).subquery()
    return select(ranked).where(ranked.c.turn <= BATCH_PER_TENANT).subquery()


def authorize(row: Outgoing) -> None:
    """Con la fila bajo FOR UPDATE (B7). Sin commit: authorize-send guarda junto con el consumo."""
    if row.sent_at is not None or row.skipped_at is not None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, {"code": "ALREADY_SENT", "message": "El mensaje ya salió"})
    if row.attempts >= MAX_ATTEMPTS or (row.retry_at and row.retry_at > clock.now_utc()):  # otro envío con una lista vieja
        raise HTTPException(status.HTTP_403_FORBIDDEN, {"code": "RETRY_LATER", "message": "El mensaje falló y todavía no toca reintentarlo"})
    row.sent_at = clock.now_utc()


def skip(db: Session, guest: dict) -> None:
    """Q37: el cupo del plan no alcanzó; queda marcada para que A10 la cuente y el tick no la repita."""
    for key, model in MODELS.items():
        if guest.get(key):
            db.execute(update(model).where(model.id == uuid.UUID(str(guest[key])), model.sent_at.is_(None)).values(skipped_at=clock.now_utc()))
            db.commit()


def is_outgoing(guest: dict) -> bool:
    return guest.get("purpose") in ("SURVEY", "CANCEL_NOTICE")


def failed(db: Session, tenant_id: uuid.UUID, guest: dict, not_after: datetime | None = None) -> None:
    """El proveedor falló después de autorizar. Repetirlo no cambia nada: sin `sent_at` ya se devolvió.
    `not_after`: cuándo se cobró el mensaje que falló; un `sent_at` posterior es de un reenvío y se queda."""
    key = "survey_id" if guest["purpose"] == "SURVEY" else "notice_id"
    model = MODELS[key]
    row = db.scalar(select(model).where(model.id == uuid.UUID(str(guest[key])), model.tenant_id == tenant_id).with_for_update())
    if row is None or row.sent_at is None or (not_after and row.sent_at > not_after):
        return
    charged_at, row.sent_at, row.attempts = row.sent_at, None, row.attempts + 1
    row.retry_at = clock.now_utc() + timedelta(minutes=RETRY_MINUTES * 2 ** (row.attempts - 1))
    modules.record_usage(db, row.tenant_id, UsageKind.WHATSAPP_MESSAGE, ref_id=row.id, quantity=-1, at=charged_at)


def counts(rows: list[Outgoing]) -> dict:
    return {"sent": sum(1 for r in rows if r.sent_at), "without_quota": sum(1 for r in rows if r.skipped_at),
            "failed": sum(1 for r in rows if r.sent_at is None and r.skipped_at is None and r.attempts >= MAX_ATTEMPTS)}
