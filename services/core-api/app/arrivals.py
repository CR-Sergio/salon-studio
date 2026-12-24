"""Entradas registradas en la puerta (Fase 4 · Operativo §2.5): lo que leen B01, el cierre (A10) y el RSVP."""
import uuid

from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session

from app.models import CheckIn, EventTable, Guest, RsvpStatus

COUNTS = CheckIn.voided_at.is_(None)  # una entrada anulada no cuenta en ninguna parte


def attending():
    """Condición SQL. MrM 24/12/2026: quien entró cuenta como confirmado aunque no haya contestado. Se deriva de las entradas,
    así que anularla lo regresa a su respuesta; la fila no gana pase ni platillo (R1 y R6 de guest_flow siguen valiendo)."""
    return or_(Guest.rsvp_status == RsvpStatus.CONFIRMED, exists().where(CheckIn.guest_id == Guest.id, COUNTS))


def expected():
    """Condición SQL: ocupa lugar en su mesa. Quien declinó y de todos modos entró, también."""
    return or_(Guest.rsvp_status != RsvpStatus.DECLINED, exists().where(CheckIn.guest_id == Guest.id, COUNTS))


def people_by_guest(db: Session, event_id: uuid.UUID) -> dict[uuid.UUID, int]:
    rows = db.execute(select(CheckIn.guest_id, func.sum(CheckIn.people)).where(CheckIn.event_id == event_id, COUNTS).group_by(CheckIn.guest_id))
    return {guest: int(people) for guest, people in rows}


def has_entered(db: Session, guest_id: uuid.UUID) -> bool:
    """Q20/Q26: desde la primera entrada de la fila, su respuesta, pases y platillos ya no cambian."""
    return db.scalar(select(exists().where(CheckIn.guest_id == guest_id, COUNTS)))


def people_entered(db: Session, event_id: uuid.UUID) -> int:
    return db.scalar(select(func.coalesce(func.sum(CheckIn.people), 0)).where(CheckIn.event_id == event_id, COUNTS))


def door_used(db: Session, event_id: uuid.UUID) -> bool:
    """La puerta registró algo, aunque después se haya anulado todo."""
    return db.scalar(select(exists().where(CheckIn.event_id == event_id)))


def summary(db: Session, event_id: uuid.UUID) -> dict:
    """B01, "notifica al anfitrión en su panel": cuántas personas entraron, las últimas filas y las que pasaron de sus pases (Q19)."""
    by_guest = select(CheckIn.guest_id, func.sum(CheckIn.people).label("people"), func.max(CheckIn.entered_at).label("last_at")).where(
        CheckIn.event_id == event_id, COUNTS).group_by(CheckIn.guest_id).subquery()
    rows = db.execute(select(Guest.id, Guest.first_name, Guest.party_size, EventTable.number, by_guest.c.people, by_guest.c.last_at)
                      .join(by_guest, by_guest.c.guest_id == Guest.id).outerjoin(EventTable, EventTable.id == Guest.table_id)
                      .order_by(by_guest.c.last_at.desc(), Guest.id)).all()
    out = [{"guest_id": str(guest), "first_name": name, "party_size": size, "table_number": table, "people": int(people), "at": at.isoformat()}
           for guest, name, size, table, people, at in rows]
    return {"people": sum(r["people"] for r in out), "latest": out[:5], "over_party": [r for r in out if r["people"] > r["party_size"]]}
