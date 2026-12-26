"""Fase 4 · recepción (Operativo §2.5 y §4 "sin dependencia de internet" · D01-D03 · docs/FASE4_DISENO.md §5).

El teléfono baja la lista del evento, valida cada pase sin red (firma Ed25519 + hash en la lista de confirmados, P-41) y guarda
las entradas en su cola. Aquí llegan después: lo que entró por la puerta ya pasó, así que se registra aunque exceda los pases, y el
exceso se muestra (Q19). El `id` de cada entrada lo pone el teléfono: reenviar la cola no duplica.
"""
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app import arrivals, clock, modules, passes
from app.db import get_db
from app.models import CheckIn, Event, EventDetails, EventStatus, EventTable, Guest, Invitation, Module, RsvpStatus, Tenant, User
from app.routers.events import _event, _event_out, events_visible_to
from app.routers.guest_tools import counts_text, share_event
from app.schemas import CheckInsIn
from app.security import door_user
from app.tenant_settings import settings_of

LONG_AGO = datetime(2000, 1, 1, tzinfo=timezone.utc)  # un reloj sin pila puede decir el año 1, que no se convierte de zona
UPLOAD_DAYS = 7  # lo que un trabajador tiene para entregar entradas de un iPad que se quedó sin red
router = APIRouter(prefix="/api/v1/events", tags=["Recepción y check-in"], dependencies=[Depends(modules.require_module(Module.CHECKIN_QR))])


def _door(db: Session, event: Event) -> dict:
    generated_at = clock.now_utc()  # antes de leer: el teléfono ordena las respuestas por esta hora y tira la más vieja
    tenant, details = db.get(Tenant, event.tenant_id), db.get(EventDetails, event.id)
    menu = details.menu_options if details else []
    entries: dict[uuid.UUID, list[CheckIn]] = {}
    for c in db.scalars(select(CheckIn).where(CheckIn.event_id == event.id, arrivals.COUNTS).order_by(CheckIn.entered_at, CheckIn.id)):
        entries.setdefault(c.guest_id, []).append(c)
    # R1 y P-42: de un evento cancelado no baja a nadie; ningún pase abre
    rows = [] if event.status == EventStatus.CANCELLED else db.execute(
        select(Guest, Invitation.qr_code_hash, EventTable.number, EventTable.name).outerjoin(Invitation, Invitation.guest_id == Guest.id)
        .outerjoin(EventTable, EventTable.id == Guest.table_id).where(Guest.event_id == event.id).order_by(Guest.first_name, Guest.id)).all()
    return {
        "event": _event_out(db, event), "timezone": tenant.timezone, "public_key": tenant.pass_public_key,
        "contact_phone": settings_of(db, tenant.id).contact_phone, "generated_at": generated_at.isoformat(),
        "guests": [{"id": str(g.id), "qr_code_hash": qr_hash if g.rsvp_status == RsvpStatus.CONFIRMED else None, "name": g.first_name,
                    "group": g.group_name, "rsvp_status": g.rsvp_status.value, "party_size": g.party_size, "table": number, "table_name": name,
                    "menu": counts_text(g.menu_counts or {}, menu), "allergies": g.allergies, "needs_high_chair": g.needs_high_chair,
                    "entries": [{"id": str(c.id), "people": c.people, "gate": c.gate, "method": c.method.value, "entered_at": c.entered_at.isoformat()}
                                for c in entries.get(g.id, [])]}
                   for g, qr_hash, number, name in rows]}


@router.get("/{event_id}/door", summary="D01-D03: lista del evento para validar pases sin internet (llave pública, confirmados, mesas y entradas)")
def get_door(event_id: uuid.UUID, user: User = Depends(door_user), db: Session = Depends(get_db)):
    event = _event(db, user, event_id)
    passes.ensure_tenant_keys(db, event.tenant_id)
    db.commit()
    return _door(db, event)


@router.post("/{event_id}/check-ins", summary="Registra y anula las entradas que el teléfono tenía en cola y regresa la lista al día")
def post_check_ins(event_id: uuid.UUID, body: CheckInsIn, user: User = Depends(door_user), db: Session = Depends(get_db)):
    event = share_event(db, _event(db, user, event_id, worker_days=UPLOAD_DAYS).id)
    # quien solo entrega lo que su iPad guardó no vuelve a ver la lista ni anula lo que registraron otros
    open_door = event.id in set(db.scalars(events_visible_to(db, user).where(Event.id == event.id)))
    wanted = {e.guest_id for e in [*body.entries, *body.voids]}
    # FOR UPDATE, como apply_tap: un "No podré asistir" queda antes o después de la primera entrada, nunca en medio (Q20)
    guests = set(db.scalars(select(Guest.id).where(Guest.event_id == event.id, Guest.id.in_(wanted)).order_by(Guest.id).with_for_update(key_share=True)))
    voids = [(v, (v.id, uuid.uuid5(v.id, str(v.guest_id)))) for v in body.voids]  # el que se repitió se guardó con el derivado
    # la cuenta y después las entradas, en el orden de delete_worker: si no, las dos se esperan entre sí
    if db.scalar(select(User.id).where(User.id == user.id).with_for_update(read=True, key_share=True)) is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "No autenticado")  # lo quitaron mientras tanto; el iPad conserva su cola
    db.execute(select(CheckIn.id).where(CheckIn.event_id == event.id, CheckIn.id.in_([i for _, ids in voids for i in ids])).order_by(CheckIn.id).with_for_update())
    now, zone = clock.now_utc(), clock.tenant_zone(db, event.tenant_id)
    last_day = event.event_date + timedelta(days=1)  # la fiesta pasa de medianoche
    results = []
    for e in body.entries:
        entered_at = max(min(e.entered_at, now), LONG_AGO)  # un reloj adelantado no puede registrar entradas del futuro
        reason = ("EVENT_CANCELLED" if event.status == EventStatus.CANCELLED else "UNKNOWN_GUEST" if e.guest_id not in guests
                  else "EVENT_NOT_TODAY" if not event.event_date <= entered_at.astimezone(zone).date() <= last_day else None)
        if reason is None:
            row = insert(CheckIn).on_conflict_do_nothing()
            values = {"event_id": event.id, "guest_id": e.guest_id, "people": e.people, "method": e.method, "gate": e.gate,
                      "device_id": body.device_id, "user_id": user.id, "entered_at": entered_at}
            db.execute(row.values(id=e.id, **values))
            if db.scalar(select(CheckIn.guest_id).where(CheckIn.id == e.id)) != e.guest_id:
                # el teléfono repitió el id de otra entrada: esta también pasó por la puerta. El id nuevo sale de los dos y reenviarla no duplica
                db.execute(row.values(id=uuid.uuid5(e.id, str(e.guest_id)), **values))
        results.append({"id": str(e.id), "status": "REJECTED" if reason else "SAVED", "reason": reason})
    voided: dict[bool, list[str]] = {True: [], False: []}
    for v, ids in voids:  # después de las entradas: una puede llegar anulada desde el teléfono
        entry = (CheckIn.id.in_(ids), CheckIn.guest_id == v.guest_id, CheckIn.event_id == event.id, arrivals.COUNTS)
        db.execute(update(CheckIn).where(*entry, *(() if open_door else (CheckIn.user_id == user.id,))).values(voided_at=now, voided_by=user.id))
        voided[open_door or db.scalar(select(CheckIn.id).where(*entry).limit(1)) is None].append(str(v.id))
    db.commit()
    return {"results": results, "voided": voided[True], "not_voided": voided[False], "door": _door(db, event) if open_door else None}
