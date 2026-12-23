"""Mesas del evento: el candado del croquis y el cupo, compartidos por B02 (`routers/layout.py`) y B03 (`routers/events.py`)."""
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import EventLayout, EventTable, Guest, RsvpStatus


def lock_layout(db: Session, event_id: uuid.UUID) -> EventLayout:
    """Se toma antes que cualquier candado de invitados: el cupo de una mesa se revisa una vez a la vez."""
    db.execute(insert(EventLayout).values(event_id=event_id, elements=[]).on_conflict_do_nothing())
    return db.scalar(select(EventLayout).where(EventLayout.event_id == event_id).with_for_update().execution_options(populate_existing=True))


def table_id(db: Session, event_id: uuid.UUID, number: int) -> uuid.UUID:
    """La mesa por número; si no existe se crea (Op §2.4: la lista trae la mesa)."""
    db.execute(insert(EventTable).values(event_id=event_id, number=number).on_conflict_do_nothing(constraint="uq_event_tables_event_number"))
    return db.scalar(select(EventTable.id).where(EventTable.event_id == event_id, EventTable.number == number))


def seated_people(db: Session, event_id: uuid.UUID, besides: list[uuid.UUID] | None = None) -> dict[uuid.UUID, int]:
    """Personas por mesa. Quien dijo que no asiste no ocupa lugar."""
    rows = db.execute(select(Guest.table_id, func.sum(Guest.party_size)).where(
        Guest.event_id == event_id, Guest.table_id.is_not(None), Guest.rsvp_status != RsvpStatus.DECLINED, Guest.id.not_in(besides or []))
        .group_by(Guest.table_id))
    return {table: int(people) for table, people in rows}


def check_seats(db: Session, table: EventTable, guests: list[Guest]) -> None:
    """Las personas de `guests` caben con quienes ya están en la mesa. Una mesa sin lugar en el croquis no tiene cupo."""
    coming = sum(g.party_size for g in guests if g.rsvp_status != RsvpStatus.DECLINED)
    if table.seats is None or not coming:
        return
    free = max(0, table.seats - seated_people(db, table.event_id, [g.id for g in guests]).get(table.id, 0))
    if coming > free:
        lugares = "1 lugar libre" if free == 1 else f"{free} lugares libres"
        personas = "1 persona" if coming == 1 else f"{coming} personas"
        raise HTTPException(status.HTTP_409_CONFLICT, {"code": "TABLE_FULL", "message": f"La mesa {table.number} tiene {lugares} y quieres sentar a {personas}"})
