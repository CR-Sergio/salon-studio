"""Mesas del evento: el candado del croquis y el cupo, compartidos por B02 (`routers/layout.py`) y B03 (`routers/events.py`)."""
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app import arrivals, modules
from app.models import Event, EventLayout, EventTable, Guest, Module, RsvpStatus, Tenant


def lock_layout(db: Session, event_id: uuid.UUID) -> EventLayout:
    """Se toma antes que cualquier candado de invitados: el cupo de una mesa se revisa una vez a la vez."""
    db.execute(insert(EventLayout).values(event_id=event_id, elements=[]).on_conflict_do_nothing())
    return db.scalar(select(EventLayout).where(EventLayout.event_id == event_id).with_for_update().execution_options(populate_existing=True))


def table_id(db: Session, event_id: uuid.UUID, number: int) -> uuid.UUID:
    """La mesa por número; si no existe se crea (Op §2.4: la lista trae la mesa)."""
    db.execute(insert(EventTable).values(event_id=event_id, number=number).on_conflict_do_nothing(constraint="uq_event_tables_event_number"))
    return db.scalar(select(EventTable.id).where(EventTable.event_id == event_id, EventTable.number == number))


def seated_people(db: Session, event_id: uuid.UUID, besides: list[uuid.UUID] | None = None) -> dict[uuid.UUID, int]:
    """Personas por mesa. Quien dijo que no asiste no ocupa lugar, salvo que haya entrado."""
    rows = db.execute(select(Guest.table_id, func.sum(Guest.party_size)).where(
        Guest.event_id == event_id, Guest.table_id.is_not(None), arrivals.expected(), Guest.id.not_in(besides or []))
        .group_by(Guest.table_id))
    return {table: int(people) for table, people in rows}


def _missing_seats(db: Session, table: EventTable, guests: list[Guest]) -> tuple[int, int] | None:
    """(personas, lugares libres) si `guests` no caben con quienes ya están en la mesa. Solo tiene cupo la mesa que está en el croquis
    de un salón con el módulo: sin él nadie podría darle más lugares."""
    coming = sum(g.party_size for g in guests if g.rsvp_status != RsvpStatus.DECLINED or arrivals.has_entered(db, g.id))
    if table.seats is None or not coming:
        return None
    if Module.CROQUIS_2D.value not in modules.effective(db.scalar(select(Tenant).join(Event, Event.tenant_id == Tenant.id).where(Event.id == table.event_id))):
        return None
    free = max(0, table.seats - seated_people(db, table.event_id, [g.id for g in guests]).get(table.id, 0))
    return (coming, free) if coming > free else None


def leave_full_table(db: Session, guest: Guest) -> None:
    """Quien había declinado y vuelve a confirmar pierde la mesa si ya le dieron su lugar a alguien más."""
    if guest.table_id and _missing_seats(db, db.get(EventTable, guest.table_id), [guest]):
        guest.table_id = None


def check_seats(db: Session, table: EventTable, guests: list[Guest]) -> None:
    if missing := _missing_seats(db, table, guests):
        coming, free = missing
        lugares = "1 lugar libre" if free == 1 else f"{free} lugares libres"
        personas = "1 persona" if coming == 1 else f"{coming} personas"
        raise HTTPException(status.HTTP_409_CONFLICT, {"code": "TABLE_FULL", "message": f"La mesa {table.number} tiene {lugares} y quieres sentar a {personas}"})
