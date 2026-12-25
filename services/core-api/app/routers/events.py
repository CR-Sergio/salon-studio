"""Sprint 11 · rutas del portal para eventos e invitados (SPRINT11_DISENO §6.1): lista de eventos, datos del evento (P-44),
B03 (importar .xlsx, tabla, corregir y confirmar a mano), invitaciones por WhatsApp dentro del cupo (Q7) y resumen de B01.

ADMIN y SALES ven todo el salón; el HOST solo sus eventos (host_invites → quotations.lead_id → events), sin columna nueva.
"""
import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import and_, case, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app import activity, arrivals, clock, guest_flow, guest_import, modules, passes
from app.db import get_db
from app.event_lifecycle import terms
from app.event_tables import check_seats, lock_layout, table_id
from app.models import (Event, EventDetails, EventStatus, EventTable, Guest, HostInvite, Invitation, Lead, Location, Module, Quotation, RsvpStatus, Tenant,
                        UsageKind, User, UserRole)
from app.routers.business_rules import get_rules
from app.routers.guest_tools import _pass_messages, apply_and_save, drawn_on_pass, lock_guest, row_of
from app.routers import whatsapp
from app.routers.whatsapp import _signed_post
from app.schemas import NO_NUL, EventDetailsIn, GuestPatch, ManualRsvpIn
from app.security import require_roles
from app.tenant_settings import event_label, settings_of

router = APIRouter(prefix="/api/v1/events", tags=["Eventos e invitados"])
portal_user = require_roles(UserRole.ADMIN, UserRole.SALES, UserRole.HOST)
guests_module = modules.require_module(Module.WHATSAPP_INVITADOS)


def events_visible_to(db: Session, user: User, worker_days: int = 1):
    """La única regla de visibilidad (§4): todo el salón para ADMIN y SALES; el HOST, solo los eventos de su lead; el trabajador,
    el evento de hoy y el de anoche, que puede pasar de medianoche."""
    q = select(Event.id).where(Event.tenant_id == user.tenant_id)
    if user.role == UserRole.HOST:
        leads = select(HostInvite.lead_id).where(HostInvite.user_id == user.id, HostInvite.lead_id.is_not(None))
        q = q.join(Quotation, Quotation.id == Event.quotation_id).where(Quotation.lead_id.in_(leads))
    if user.role == UserRole.WORKER:
        today = clock.tenant_today(db, user.tenant_id)
        q = q.where(Event.event_date.between(today - timedelta(days=worker_days), today))
    return q


def _event(db: Session, user: User, event_id: uuid.UUID, worker_days: int = 1) -> Event:
    event = db.scalar(select(Event).where(Event.id == event_id, Event.id.in_(events_visible_to(db, user, worker_days))))
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Evento no encontrado")
    return event


def _open_event(db: Session, user: User, event_id: uuid.UUID) -> Event:
    """Para lo que escribe: un evento cerrado o cancelado es de solo lectura (SPRINT11B_DISENO §5.6)."""
    event = _event(db, user, event_id)
    _reject_finished(event)
    return event


def _reject_finished(event: Event) -> None:
    if event.status != EventStatus.CONFIRMED:
        raise HTTPException(status.HTTP_409_CONFLICT, {"code": "EVENT_NOT_OPEN", "message": {
            EventStatus.CLOSED: "El evento ya se cerró: solo se puede consultar",
            EventStatus.CANCELLED: "El evento está cancelado: solo se puede consultar"}[event.status]})


def _event_out(db: Session, event: Event) -> dict:
    loc = db.get(Location, event.location_id)
    return {"id": str(event.id), "title": event.title, "event_type": event.event_type.value if event.event_type else None,
            "event_date": event.event_date.isoformat(), "max_capacity": event.max_capacity, "location": loc.name if loc else None,
            "status": event.status.value, "timezone": db.get(Tenant, event.tenant_id).timezone,
            "closed_at": event.closed_at.isoformat() if event.closed_at else None,
            "cancelled_at": event.cancelled_at.isoformat() if event.cancelled_at else None}


@router.get("", summary="Eventos del salón con su estado (ADMIN y SALES: todo el salón; HOST: los suyos; WORKER: el de hoy)")
def list_events(user: User = Depends(require_roles(UserRole.ADMIN, UserRole.SALES, UserRole.HOST, UserRole.WORKER)), db: Session = Depends(get_db)):
    # Operativo §2.3 y §2.5: primero lo de hoy y lo próximo; abajo lo pasado, del más reciente al más viejo
    # para el trabajador, el evento de anoche todavía está en curso
    since = clock.tenant_today(db, user.tenant_id) - timedelta(days=1 if user.role == UserRole.WORKER else 0)
    past = Event.event_date < since
    events = db.scalars(select(Event).where(Event.id.in_(events_visible_to(db, user)))
                        .order_by(past, case((~past, Event.event_date)), Event.event_date.desc()))
    # el mapa de identidad es débil: mientras estas filas sigan referenciadas, _event_out no vuelve a la base por cada evento
    loaded = db.get(Tenant, user.tenant_id), db.scalars(select(Location).where(Location.tenant_id == user.tenant_id)).all()
    return [_event_out(db, e) for e in events]


# ---------- datos del evento (P-44) ----------
def _details_out(d: EventDetails | None) -> dict:
    if d is None:
        return {"configured": False, "host_names": "", "reception_time": None, "dress_code": None, "parking": None,
                "menu_options": [], "rsvp_deadline": None}
    return {"configured": True, "host_names": d.host_names, "reception_time": d.reception_time.isoformat() if d.reception_time else None,
            "dress_code": d.dress_code, "parking": d.parking, "menu_options": d.menu_options,
            "rsvp_deadline": d.rsvp_deadline.isoformat() if d.rsvp_deadline else None}


@router.get("/{event_id}/details", summary="EVENT_DETAILS (P-44)")
def get_details(event_id: uuid.UUID, user: User = Depends(portal_user), db: Session = Depends(get_db)):
    return _details_out(db.get(EventDetails, _event(db, user, event_id).id))


@router.put("/{event_id}/details", summary="Guarda EVENT_DETAILS: anfitriones, horario, vestimenta, estacionamiento, platillos y fecha límite")
def put_details(event_id: uuid.UUID, body: EventDetailsIn, user: User = Depends(portal_user), db: Session = Depends(get_db)):
    event = _open_event(db, user, event_id)
    if body.rsvp_deadline and body.rsvp_deadline > event.event_date:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, {
            "code": "RSVP_DEADLINE_AFTER_EVENT", "message": "La fecha límite no puede ser posterior a la fecha del evento"})
    # FOR UPDATE choca con el FOR SHARE de lock_guest: un toque de RSVP queda antes o después del cambio de menú
    event = db.scalar(select(Event).where(Event.id == event.id).with_for_update().execution_options(populate_existing=True))
    _reject_finished(event)
    d = db.get(EventDetails, event.id)
    now = _details_out(d)
    if any(now[field] != value for field, value in (body.seen or {}).items()):
        raise HTTPException(status.HTTP_409_CONFLICT, {"code": "EVENT_DETAILS_CHANGED", "message":
            "Alguien más cambió los datos del evento mientras los editabas. Ya ves lo más reciente: revisa y vuelve a guardar"})
    d = d or EventDetails(event_id=event.id)
    _reject_dropping_chosen_dishes(db, event, d.menu_options or [], {m.code for m in body.menu_options})
    data = body.model_dump(exclude={"seen"})
    data["menu_options"] = [m.model_dump(exclude_none=True) for m in body.menu_options]
    for k, v in data.items():
        setattr(d, k, v)
    db.add(d)
    db.commit()
    return _details_out(d)


def _reject_dropping_chosen_dishes(db: Session, event: Event, current: list[dict], kept: set[str]) -> None:
    """R6 (el reparto suma los pases): no se quita ni se recodifica un platillo que ya eligieron filas confirmadas."""
    dropped = [m for m in current if m["code"] not in kept]
    if not dropped:
        return
    confirmed = db.scalars(select(Guest.menu_counts).where(Guest.event_id == event.id, Guest.rsvp_status == RsvpStatus.CONFIRMED)).all()
    in_use = []
    for m in dropped:
        people = sum(counts.get(m["code"], 0) for counts in confirmed)
        if people:
            chose = "persona confirmada lo eligió" if people == 1 else "personas confirmadas lo eligieron"
            in_use.append(f"«{m['name']}»: {people} {chose}")
    if in_use:
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "MENU_OPTION_IN_USE", "message": f"No se puede quitar ni cambiar de código. {'; '.join(in_use)}"})


# ---------- B03 ----------
def _tables(db: Session, event_id: uuid.UUID) -> dict[uuid.UUID, int]:
    return dict(db.execute(select(EventTable.id, EventTable.number).where(EventTable.event_id == event_id)).all())


def _pass_party_outdated(g: Guest, inv: Invitation) -> bool:
    return inv.pass_party_size is not None and inv.pass_party_size != g.party_size


def pass_outdated(event: Event, g: Guest, inv: Invitation | None, tables: dict, today: date) -> bool:
    """MrM 24/12/2026: antes del día del evento, el pase enviado dice otra mesa u otros pases y se puede reenviar. Ese día se queda como está."""
    now = tables.get(g.table_id)
    return (event.status == EventStatus.CONFIRMED and today < event.event_date and g.rsvp_status == RsvpStatus.CONFIRMED and g.has_whatsapp
            and inv is not None and inv.pass_sent_at is not None
            and ((now is not None and now != inv.pass_table_number) or _pass_party_outdated(g, inv)))


def _guest_out(g: Guest, inv: Invitation | None, tables: dict, entered: int = 0, outdated: bool = False) -> dict:
    return {"id": str(g.id), "first_name": g.first_name, "phone": g.phone, "group_name": g.group_name,
            "table_number": tables.get(g.table_id), "party_size": g.party_size, "rsvp_status": g.rsvp_status.value,
            "selected_menu": g.selected_menu, "menu_counts": g.menu_counts, "allergies": g.allergies, "needs_high_chair": g.needs_high_chair,
            "entered": entered, "pass_outdated": outdated, "pass_party_outdated": outdated and _pass_party_outdated(g, inv),
            "late_rsvp_at": g.late_rsvp_at.isoformat() if g.late_rsvp_at else None,
            "late_rsvp_tap": g.late_rsvp_tap.value if g.late_rsvp_tap else None,
            "invitation": None if inv is None else {"sent_at": inv.sent_at.isoformat() if inv.sent_at else None,
                                                    "delivered": inv.sent_at is not None and inv.whatsapp_msg_id is not None,
                                                    "confirmed_at": inv.confirmed_at.isoformat() if inv.confirmed_at else None,
                                                    "pass_sent": inv.pass_sent_at is not None}}


def _over_capacity(db: Session, event: Event) -> dict | None:
    """Q23: la lista pasa del aforo contratado más la tolerancia (Operativo §3.1). Avisa, no bloquea."""
    limit = terms(db.get(Quotation, event.quotation_id).breakdown_json, event.max_capacity).threshold
    people = db.scalar(select(func.coalesce(func.sum(Guest.party_size), 0)).where(Guest.event_id == event.id, arrivals.expected()))
    return {"people": people, "limit": limit} if limit is not None and people > limit else None


@router.post("/{event_id}/guests/import", status_code=status.HTTP_201_CREATED,
             summary="B03: importa el .xlsx (nombre, teléfono, grupo, mesa, pases). Todo o nada (Q6)")
def import_guests(event_id: uuid.UUID, file: UploadFile = File(...), user: User = Depends(portal_user), db: Session = Depends(get_db)):
    event = _open_event(db, user, event_id)
    rules = get_rules(db, event.tenant_id)
    # una importación a la vez por evento: comparten mesas y teléfonos. No es el candado de la fila, que detendría los RSVP mientras se lee
    db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(str(event.id), 0))))
    db.refresh(event)
    _reject_finished(event)
    data = file.file.read(guest_import.MAX_UPLOAD_BYTES + 1)  # el tope se revisa sin leer de más
    existing = set(db.scalars(select(Guest.phone).where(Guest.event_id == event.id, Guest.phone.is_not(None))))
    try:
        rows = guest_import.parse(data, existing, rules.max_party_size)
    except guest_import.ImportFailed as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, {
            "code": "IMPORT_ERRORS", "message": "El archivo tiene errores; no se guardó nada",
            "max_party_size": rules.max_party_size, "errors": [{"row": x.row, "field": x.field, "code": x.code} for x in e.errors]})
    lock_layout(db, event.id)  # las mesas de la lista se crean aquí
    db.refresh(event, with_for_update=True)  # pudo cancelarse mientras se leía el archivo
    _reject_finished(event)
    for r in rows:
        db.add(Guest(event_id=event.id, first_name=r.first_name, phone=r.phone, group_name=r.group_name, party_size=r.party_size,
                     table_id=table_id(db, event.id, r.table_number) if r.table_number else None))
    db.commit()
    return {"imported": len(rows), "over_capacity": _over_capacity(db, event) if rules.warn_over_capacity else None}


@router.get("/{event_id}/guests", summary="B03: invitados con estado, pases, reparto, grupo, mesa, alergias y silla para bebé")
def list_guests(event_id: uuid.UUID, rsvp_status: RsvpStatus | None = Query(None, alias="status"), group: str | None = Query(None, max_length=120, pattern=NO_NUL),
                user: User = Depends(portal_user), db: Session = Depends(get_db)):
    event = _event(db, user, event_id)
    q = select(Guest, Invitation).outerjoin(Invitation, Invitation.guest_id == Guest.id).where(Guest.event_id == event.id)
    if rsvp_status:
        q = q.where(arrivals.attending() if rsvp_status == RsvpStatus.CONFIRMED else and_(Guest.rsvp_status == rsvp_status, ~arrivals.attending()))
    if group:
        q = q.where(Guest.group_name == group)
    tables = _tables(db, event.id)
    entered, today = arrivals.people_by_guest(db, event.id), clock.tenant_today(db, event.tenant_id)
    return [_guest_out(g, inv, tables, entered.get(g.id, 0), pass_outdated(event, g, inv, tables, today)) for g, inv in db.execute(q.order_by(Guest.group_name.nulls_last(), Guest.first_name)).all()]


def _guest_in_event(db: Session, event: Event, guest_id: uuid.UUID) -> tuple[Guest, Event]:
    owner = db.scalar(select(Guest.event_id).where(Guest.id == guest_id))
    if owner != event.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invitado no encontrado")
    return lock_guest(db, guest_id)


def _menu(db: Session, event: Event) -> list[dict]:
    d = db.get(EventDetails, event.id)
    return list(d.menu_options) if d else []


def _guest_now(db: Session, event: Event, guest: Guest) -> dict:
    inv, tables = db.scalar(select(Invitation).where(Invitation.guest_id == guest.id)), _tables(db, event.id)
    return _guest_out(guest, inv, tables, arrivals.people_by_guest(db, event.id).get(guest.id, 0),
                      pass_outdated(event, guest, inv, tables, clock.tenant_today(db, event.tenant_id)))


def _reject_unseen(db: Session, guest: Guest, seen: dict | None) -> None:
    now = _guest_out(guest, None, _tables(db, guest.event_id))
    if any(now[field] != value for field, value in (seen or {}).items()):
        raise HTTPException(status.HTTP_409_CONFLICT, {"code": "GUEST_CHANGED", "message": f"La fila de {guest.first_name} cambió mientras la editabas. Ya ves lo más reciente: revisa y vuelve a guardar"})


@router.patch("/{event_id}/guests/{guest_id}", summary="B03: corrige grupo, mesa, alergias, silla, pases y reparto (no el RSVP)")
def patch_guest(event_id: uuid.UUID, guest_id: uuid.UUID, body: GuestPatch, user: User = Depends(portal_user), db: Session = Depends(get_db)):
    event, sent = _event(db, user, event_id), body.model_fields_set
    limit = get_rules(db, event.tenant_id).max_party_size if body.party_size else None  # antes de los candados: puede hacer commit
    if sent & {"table_number", "party_size"}:
        lock_layout(db, event.id)
    guest, event = _guest_in_event(db, event, guest_id)
    _reject_finished(event)
    _reject_unseen(db, guest, body.seen)
    before = (guest.table_id, guest.party_size)
    if limit and body.party_size > max(limit, guest.party_size):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, {"code": "PARTY_TOO_LARGE", "message": f"El salón permite hasta {limit} {'pase' if limit == 1 else 'pases'} por invitación"})
    if "party_size" in sent or "menu_counts" in sent:
        invitation = db.scalar(select(Invitation).where(Invitation.guest_id == guest.id))
        try:
            new = guest_flow.edit_party(row_of(guest, invitation), body.party_size or guest.party_size, body.menu_counts, _menu(db, event),
                                        checked_in=arrivals.has_entered(db, guest.id))
        except guest_flow.EditRefused as e:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, {"code": str(e), "message": {
                "MENU_COUNTS_MISMATCH": "El reparto de platillos debe sumar los pases", "UNKNOWN_DISH": "Ese platillo no está en el menú",
                "ALREADY_CHECKED_IN": "Alguien de la fila ya entró: los pases y el reparto ya no cambian"}[str(e)]})
        guest.party_size, guest.menu_counts, guest.selected_menu = new.party_size, dict(new.menu_counts), new.selected_menu
    if "table_number" in sent:
        guest.table_id = table_id(db, event.id, body.table_number) if body.table_number else None
    if guest.table_id and (guest.table_id != before[0] or guest.party_size > before[1]):
        check_seats(db, db.get(EventTable, guest.table_id), [guest])
    for field in ("group_name", "allergies"):
        if field in sent:
            setattr(guest, field, (getattr(body, field) or "").strip() or None)
    if "needs_high_chair" in sent and body.needs_high_chair is not None:
        guest.needs_high_chair = body.needs_high_chair
    db.commit()
    return _guest_now(db, event, guest)


@router.post("/{event_id}/guests/{guest_id}/rsvp", summary="B03 (Q25): el salón confirma o declina una fila con la misma regla, sin fecha límite")
def manual_rsvp(event_id: uuid.UUID, guest_id: uuid.UUID, body: ManualRsvpIn, user: User = Depends(portal_user), db: Session = Depends(get_db)):
    guest, event = _guest_in_event(db, _event(db, user, event_id), guest_id)
    if body.action == "CONFIRM" and not body.dish:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Elige el platillo de la fila")
    _reject_unseen(db, guest, body.seen)
    inv_id = db.scalar(select(Invitation.id).where(Invitation.guest_id == guest.id)) or uuid.uuid4()
    tap = guest_flow.PickDish(inv_id, body.dish) if body.action == "CONFIRM" else guest_flow.Decline(inv_id)
    out = apply_and_save(db, guest, event, tap, deadline_applies=False)
    if out.kind == "REFUSED":
        raise HTTPException(status.HTTP_409_CONFLICT, {"code": out.reason, "message": out.messages[0]["text"]})
    verb = "Confirmó" if body.action == "CONFIRM" else "Declinó"
    _log(db, event, user, f"{verb} a mano a {guest.first_name} ({guest.party_size} {'pase' if guest.party_size == 1 else 'pases'}) desde la lista de invitados")
    drawn = drawn_on_pass(db, guest)
    db.commit()  # antes del broker: authorize-send toma la fila del invitado (FOR SHARE)
    not_sent = None
    if out.kind == "PASS":  # Q25 (MrM 22/11/2026): el pase sale por WhatsApp
        messages = [m for m in out.messages if "image" in m or "location" in m]
        not_sent = _send_pass(db, guest, event, messages, drawn) if messages else "PASS_NOT_GENERATED"
    db.expire_all()
    return {**_guest_now(db, event, db.get(Guest, guest.id)), "pass_not_sent": not_sent}


def _log(db: Session, event: Event, user: User, text: str) -> None:
    """La bitácora del lead del evento (A03) guarda quién confirmó o declinó (Q25)."""
    lead = db.get(Lead, db.scalar(select(Quotation.lead_id).where(Quotation.id == event.quotation_id)))
    if lead is not None:
        activity.log(db, lead, user, "RSVP", text)


def _send_pass(db: Session, guest: Guest, event: Event, messages: list[dict], drawn: dict) -> str | None:
    """Manda el pase vigente por el broker (imagen y ubicación; fuera de la ventana de 24 h, la plantilla pase_listo).
    Regresa por qué no salió (NO_PHONE, QUOTA_EXCEEDED, …) o None. Si no sale, B01 la muestra "sin pase enviado"."""
    if not guest.has_whatsapp:
        return "NO_PHONE"
    inv = db.scalar(select(Invitation).where(Invitation.guest_id == guest.id))
    job = {"kind": "GUESTS", "action": "SEND_GUEST_PASS", "tenant_id": str(event.tenant_id), "event_id": str(event.id),
           "modules": modules.effective(db.get(Tenant, event.tenant_id)), **guest.address, "invitation_id": str(inv.id),
           "qr_code_hash": inv.qr_code_hash, **drawn, "messages": messages}
    db.commit()  # suelta la conexión: el broker tarda y también le pregunta a core-api
    try:
        r = _signed_post("/internal/jobs", job)
    except HTTPException:  # el broker no responde
        return "BROKER_UNAVAILABLE"
    if r.status_code < 400:
        return None
    detail = (r.json() if r.headers.get("content-type", "").startswith("application/json") else {}).get("detail")
    return detail.get("code", "NOT_SENT") if isinstance(detail, dict) else "NOT_SENT"


PASS_NOT_SENT = {"NO_PHONE": (409, "La fila no tiene teléfono de WhatsApp"),
                 "PASS_NOT_GENERATED": (503, "El almacén de imágenes no responde y el pase no se generó; inténtalo de nuevo"),
                 "QUOTA_EXCEEDED": (429, "Llegaste al límite de mensajes de WhatsApp de tu plan"),
                 "NO_CHANNEL": (409, "El salón no tiene un número de WhatsApp activo"),
                 "MODULE_NOT_ENABLED": (409, "El WhatsApp de invitados no está activo en tu plan")}


@router.post("/{event_id}/guests/{guest_id}/pass", summary="B01 (Q25): manda el pase de una fila confirmada que quedó sin él, o el nuevo si cambió de mesa o de pases")
def resend_pass(event_id: uuid.UUID, guest_id: uuid.UUID, user: User = Depends(portal_user), db: Session = Depends(get_db)):
    guest, event = _guest_in_event(db, _event(db, user, event_id), guest_id)
    _reject_finished(event)
    inv = db.scalar(select(Invitation).where(Invitation.guest_id == guest.id))
    details = db.get(EventDetails, event.id)
    if guest.rsvp_status != RsvpStatus.CONFIRMED or inv is None or not inv.qr_code_hash or details is None:
        raise HTTPException(status.HTTP_409_CONFLICT, {"code": "NO_PASS", "message": "La fila no está confirmada: no tiene pase"})
    messages = _pass_messages(db, guest, event, details, passes.sign(passes.ensure_tenant_keys(db, event.tenant_id), event.id, guest.id))
    if inv.pass_sent_at is not None:  # solo cambia la imagen: la ubicación ya la tiene, y así cuesta un mensaje
        messages = messages[:1]
    drawn = drawn_on_pass(db, guest)
    db.commit()
    reason = _send_pass(db, guest, event, messages, drawn) if messages else "PASS_NOT_GENERATED"
    if reason:
        code, text = PASS_NOT_SENT.get(reason, (502, "El pase no salió por WhatsApp; inténtalo de nuevo"))
        raise HTTPException(code, {"code": reason, "message": text})
    return {"sent": True}


# ---------- invitaciones (Q7) ----------
@router.post("/{event_id}/invitations/send", status_code=status.HTTP_202_ACCEPTED,
             summary="B03: manda la plantilla invitacion_evento a las filas que faltan; un lote que no cabe en el cupo se rechaza completo")
def send_invitations(event_id: uuid.UUID, user: User = Depends(portal_user), db: Session = Depends(get_db), _: User = Depends(guests_module)):
    event = _open_event(db, user, event_id)
    details = db.get(EventDetails, event.id)
    if details is None or not details.host_names or not details.menu_options:
        raise HTTPException(status.HTTP_409_CONFLICT, {"code": "EVENT_DETAILS_INCOMPLETE",
                                                       "message": "Completa los datos del evento: anfitriones y platillos"})
    if whatsapp.WHATSAPP_SIMULATOR:  # P-39: en desarrollo el canal simulado (con sus plantillas aprobadas) debe existir
        whatsapp.simulator_channel(db, event.tenant_id)
    event = db.scalar(select(Event).where(Event.id == event.id).with_for_update().execution_options(populate_existing=True))
    _reject_finished(event)
    pending = db.execute(select(Guest, Invitation).outerjoin(Invitation, Invitation.guest_id == Guest.id)
                         .where(Guest.event_id == event.id, Guest.has_whatsapp, Invitation.sent_at.is_(None))
                         .order_by(Guest.first_name).with_for_update(of=Guest)).all()
    if not pending:
        return {"queued": 0}
    tenant = modules.lock_tenant(db, event.tenant_id)
    if tenant.max_whatsapp_month is not None:  # Q7: el lote cuenta filas (una plantilla por fila), no personas
        remaining = max(0, tenant.max_whatsapp_month - modules.usage_this_month(db, tenant, UsageKind.WHATSAPP_MESSAGE))
        if len(pending) > remaining:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, {
                "code": "QUOTA_EXCEEDED", "requested": len(pending), "remaining": remaining, "missing": len(pending) - remaining,
                "message": f"El lote de {len(pending)} invitaciones no cabe en el cupo del plan: faltan {len(pending) - remaining}."})
    loc = db.get(Location, event.location_id)
    items = []
    for guest, inv in pending:
        if inv is None:
            inv = Invitation(guest_id=guest.id)
            db.add(inv)
            db.flush()
        items.append({"invitation_id": str(inv.id), **guest.address, "vars": {
            "hosts": details.host_names, "event_type": event_label(settings_of(db, event.tenant_id), event.event_type.value) if event.event_type else "", "title": event.title,
            "event_date": event.event_date.isoformat(), "location": loc.name if loc else "",
            "rsvp_deadline": details.rsvp_deadline.isoformat() if details.rsvp_deadline else None, "party_size": guest.party_size}})
    db.commit()  # las invitaciones existen antes de que el broker pida autorizar cada una
    r = _signed_post("/internal/jobs", {"kind": "GUESTS", "action": "SEND_GUEST_INVITATIONS", "tenant_id": str(event.tenant_id),
                                        "event_id": str(event.id), "modules": modules.effective(tenant), "items": items})
    if r.status_code >= 400:
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        raise HTTPException(r.status_code, data.get("detail", "El broker de WhatsApp rechazó el envío"))
    return {"queued": len(items)}


# ---------- B01 (§6.5) ----------
@router.get("/{event_id}/rsvp-summary", summary="B01: personas por estado, platillos, invitaciones por fila e intentos tardíos (Q3)")
def rsvp_summary(event_id: uuid.UUID, user: User = Depends(portal_user), db: Session = Depends(get_db)):
    event = _event(db, user, event_id)
    rows = db.execute(select(Guest, Invitation).outerjoin(Invitation, Invitation.guest_id == Guest.id).where(Guest.event_id == event.id)).all()
    entered, tables, today = arrivals.people_by_guest(db, event.id), _tables(db, event.id), clock.tenant_today(db, event.tenant_id)
    people = {s: sum(g.party_size for g, _ in rows if (RsvpStatus.CONFIRMED if g.id in entered else g.rsvp_status) == s) for s in RsvpStatus}
    dish_count: dict[str, int] = {}
    for g, _ in rows:
        if g.rsvp_status == RsvpStatus.CONFIRMED:
            for code, n in (g.menu_counts or {}).items():
                dish_count[code] = dish_count.get(code, 0) + n
    sent = sum(1 for _, inv in rows if inv is not None and inv.sent_at is not None)
    late = sorted((g for g, _ in rows if g.late_rsvp_at), key=lambda g: g.late_rsvp_at, reverse=True)
    return {
        "event": {**_event_out(db, event), "days_left": (event.event_date - today).days},
        "people": {"confirmed": people[RsvpStatus.CONFIRMED], "declined": people[RsvpStatus.DECLINED], "pending": people[RsvpStatus.PENDING],
                   "total": sum(people.values()), "without_table": sum(g.party_size for g, _ in rows if g.table_id is None and (g.rsvp_status != RsvpStatus.DECLINED or g.id in entered))},
        "dishes": [{"code": m["code"], "name": m["name"], "count": dish_count.get(m["code"], 0)} for m in _menu(db, event)],
        "invitations": {"rows": len(rows), "sent": sent, "not_sent": len(rows) - sent},
        "rows_with_allergies": sum(1 for g, _ in rows if g.allergies), "rows_with_high_chair": sum(1 for g, _ in rows if g.needs_high_chair),
        "without_pass": [{"guest_id": str(g.id), "first_name": g.first_name, "party_size": g.party_size, "has_phone": g.has_whatsapp}
                         for g, inv in sorted(rows, key=lambda x: x[0].first_name)
                         if g.rsvp_status == RsvpStatus.CONFIRMED and (inv is None or inv.pass_sent_at is None)],
        "outdated_passes": [{"guest_id": str(g.id), "first_name": g.first_name, "pass_table": inv.pass_table_number, "table_number": tables.get(g.table_id),
                             **({"pass_party_size": inv.pass_party_size, "party_size": g.party_size} if _pass_party_outdated(g, inv) else {})}
                            for g, inv in sorted(rows, key=lambda x: x[0].first_name) if pass_outdated(event, g, inv, tables, today)],
        "late_attempts": [{"guest_id": str(g.id), "first_name": g.first_name, "tap": g.late_rsvp_tap.value, "at": g.late_rsvp_at.isoformat()}
                          for g in late],
        "arrivals": arrivals.summary(db, event.id),
    }
