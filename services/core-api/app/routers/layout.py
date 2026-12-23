"""Fase 4 · B02 croquis de mesas (Operativo §2.4 · SRS §6 Fase 4 "distribución métrica de mesas" · docs/FASE4_DISENO.md §4).

Todo lo que cambia mesas o quién se sienta en ellas toma primero el candado del croquis (`lock_layout`): así el cupo de una mesa
se revisa una vez a la vez. `version` evita que dos personas se pisen: quien guarda sobre un croquis viejo recibe 409. `last_save`
reconoce a la misma pantalla cuando repite un guardado porque la red perdió la respuesta.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import modules, seating
from app.db import get_db
from app.event_tables import check_seats, lock_layout, seated_people
from app.models import Event, EventLayout, EventTable, Guest, Location, Module, RsvpStatus, TableShape, User
from app.routers.events import _event, _event_out, _reject_finished, portal_user
from app.routers.guest_tools import share_event
from app.schemas import LayoutElement, LayoutIn, LayoutTable, SeatingIn

router = APIRouter(prefix="/api/v1/events", tags=["Croquis de mesas"], dependencies=[Depends(modules.require_module(Module.CROQUIS_2D))])
GEOMETRY = ("shape", "x_m", "y_m", "length_m", "width_m", "rotation_deg", "seats")


def _conflict(code: str, message: str) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, {"code": code, "message": message})


def _room(db: Session, event: Event) -> tuple[Location, seating.Room | None]:
    loc = db.get(Location, event.location_id)
    return loc, seating.Room(float(loc.length_m), float(loc.width_m)) if loc.length_m and loc.width_m else None


def _editing(db: Session, user: User, event_id: uuid.UUID) -> tuple[Event, EventLayout]:
    """Orden de candados: croquis, evento, invitados. Con el evento tomado, un cierre o un envío de invitaciones queda antes o después."""
    layout = lock_layout(db, _event(db, user, event_id).id)
    event = share_event(db, layout.event_id)
    _reject_finished(event)
    return event, layout


def _table_out(t: EventTable, seated: int) -> dict:
    placed = t.shape is not None
    return {"number": t.number, "name": t.name, "seated": seated, "placed": placed, "shape": t.shape.value if placed else None, "seats": t.seats,
            "rotation_deg": t.rotation_deg, **{k: float(getattr(t, k)) if placed else None for k in ("x_m", "y_m", "length_m", "width_m")}}


def _layout_out(db: Session, event: Event) -> dict:
    layout = db.get(EventLayout, event.id)
    loc, room = _room(db, event)
    seated = seated_people(db, event.id)
    tables = db.scalars(select(EventTable).where(EventTable.event_id == event.id).order_by(EventTable.number))
    return {"event": _event_out(db, event), "version": layout.version if layout else 0,
            "room": {"name": loc.name, "length_m": room.length_m if room else None, "width_m": room.width_m if room else None},
            "tables": [_table_out(t, seated.get(t.id, 0)) for t in tables], "elements": layout.elements if layout else []}


@router.get("/{event_id}/layout", summary="B02: medidas del recinto, mesas (con personas sentadas) y elementos del croquis")
def get_layout(event_id: uuid.UUID, user: User = Depends(portal_user), db: Session = Depends(get_db)):
    return _layout_out(db, _event(db, user, event_id))


def _reject_outside(room: seating.Room, moved: list[tuple[str, LayoutTable | LayoutElement]]) -> None:
    out = [label for label, p in moved if not seating.fits(room, p, getattr(p, "shape", None) == TableShape.ROUND)]
    if out:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, {
            "code": "OUT_OF_ROOM", "message": f"No cabe dentro del recinto ({room.length_m:g} × {room.width_m:g} m): {', '.join(out)}"})


def _json(element: LayoutElement) -> dict:
    return {**element.model_dump(), **{k: float(getattr(element, k)) for k in ("x_m", "y_m", "length_m", "width_m")}}


@router.put("/{event_id}/layout", summary="B02: guarda el croquis; 409 LAYOUT_CHANGED si otra persona lo cambió antes")
def put_layout(event_id: uuid.UUID, body: LayoutIn, user: User = Depends(portal_user), db: Session = Depends(get_db)):
    event, layout = _editing(db, user, event_id)
    _, room = _room(db, event)
    if room is None:
        raise _conflict("ROOM_WITHOUT_MEASURES", "El recinto no tiene largo y ancho: el salón los captura en Recintos")
    last = layout.last_save
    mine = bool(body.save and last and last["screen"] == str(body.save.screen))
    if mine and body.save.seq <= last["seq"]:  # repetido, o uno viejo que llegó tarde
        return _layout_out(db, event)
    base = last["base"] if mine else layout.version  # desde aquí solo ha guardado esta pantalla
    if not base <= body.version <= layout.version:
        raise _conflict("LAYOUT_CHANGED", "Alguien más cambió el croquis. Se cargó la versión más reciente")
    known = {t.number: t for t in db.scalars(select(EventTable).where(EventTable.event_id == event.id))}
    elements = [_json(e) for e in body.elements]

    def same_place(t: LayoutTable) -> bool:  # si el salón corrige las medidas del recinto, lo que nadie movió no impide guardar
        old = known.get(t.number)
        return old is not None and all(getattr(old, k) == getattr(t, k) for k in GEOMETRY)

    _reject_outside(room, [(f"mesa {t.number}", t) for t in body.tables if not same_place(t)]
                    + [(e.name, e) for e, saved in zip(body.elements, elements) if saved not in layout.elements])
    seated = seated_people(db, event.id)
    busy = [n for n in body.removed if n in known and seated.get(known[n].id)]
    if busy:
        raise _conflict("TABLE_HAS_GUESTS", f"Primero deja sin invitados: mesa {', '.join(map(str, sorted(busy)))}")
    db.execute(delete(EventTable).where(EventTable.event_id == event.id, EventTable.number.in_(body.removed)))
    for t in body.tables:
        row = known.get(t.number)
        if row is None:
            row = EventTable(event_id=event.id, number=t.number)
            db.add(row)
        row.name = t.name or None
        for k in GEOMETRY:
            setattr(row, k, getattr(t, k))
    layout.last_save = {"screen": str(body.save.screen), "seq": body.save.seq, "base": base} if body.save else None
    layout.elements, layout.version = elements, layout.version + 1
    db.commit()
    return _layout_out(db, event)


@router.post("/{event_id}/layout/seating", summary="B02: sienta filas de invitados en una mesa, o las deja sin mesa")
def seat_guests(event_id: uuid.UUID, body: SeatingIn, user: User = Depends(portal_user), db: Session = Depends(get_db)):
    event, _ = _editing(db, user, event_id)
    ids = set(body.guest_ids)
    guests = list(db.scalars(select(Guest).where(Guest.event_id == event.id, Guest.id.in_(ids)).order_by(Guest.id).with_for_update()))
    if len(guests) != len(ids):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invitado no encontrado")
    if body.seen is not None:
        numbers = {t.id: t.number for t in db.scalars(select(EventTable).where(EventTable.event_id == event.id))}
        moved = next((g for g in guests if g.id in body.seen and numbers.get(g.table_id) != body.seen[g.id]), None)
        if moved:
            now = f"está en la mesa {numbers[moved.table_id]}" if moved.table_id else "ya no tiene mesa"
            raise _conflict("GUEST_MOVED", f"Alguien más cambió a {moved.first_name}: {now}. Revisa y vuelve a intentar")
    table = None
    if body.table_number is not None:
        table = db.scalar(select(EventTable).where(EventTable.event_id == event.id, EventTable.number == body.table_number))
        if table is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Esa mesa ya no está en el croquis")
        check_seats(db, table, guests)
    for g in guests:
        g.table_id = table.id if table else None
    db.commit()
    return _layout_out(db, event)


@router.post("/{event_id}/layout/auto-seat", summary="B02 \"Asignar automáticamente por grupo\": sienta a quienes no tienen mesa, sin mover a nadie")
def auto_seat(event_id: uuid.UUID, user: User = Depends(portal_user), db: Session = Depends(get_db)):
    event, _ = _editing(db, user, event_id)
    tables = {t.id: t for t in db.scalars(select(EventTable).where(EventTable.event_id == event.id))}
    guests = list(db.scalars(select(Guest).where(Guest.event_id == event.id, Guest.rsvp_status != RsvpStatus.DECLINED).order_by(Guest.id).with_for_update()))
    seated = seated_people(db, event.id)
    # la mesa de honor se llena a mano
    free = {t.number: max(0, t.seats - seated.get(t.id, 0)) for t in tables.values() if t.shape in (TableShape.ROUND, TableShape.RECTANGULAR)}
    placed = seating.seat_by_group([seating.Party(g.id, g.group_name, g.party_size, tables[g.table_id].number if g.table_id else None) for g in guests], free)
    by_number = {t.number: t.id for t in tables.values()}
    for g in guests:
        if g.id in placed:
            g.table_id = by_number[placed[g.id]]
    done = sum(g.party_size for g in guests if g.id in placed)
    left = sum(g.party_size for g in guests if g.table_id is None)
    db.commit()
    return {**_layout_out(db, event), "assigned_people": done, "unassigned_people": left}
