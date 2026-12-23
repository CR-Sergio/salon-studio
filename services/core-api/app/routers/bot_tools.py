"""Sprint 10 · herramientas del bot comercial (PLAN_FASE3 §3 y §10) como rutas internas firmadas para el broker.

find_or_create_lead, check_availability, hold_date, book_appointment, estimate_quote, send_quotation y handoff.
El core-api sigue siendo el dueño de los datos (§1): reutiliza el motor de reglas (pricing.calculate), los folios y el
apartado de 48 h de la Fase 1. Lo que hace el bot queda en la bitácora del lead como "Bot de WhatsApp".
Las cifras solo salen del motor (guardarrail 2): estimate_quote nunca guarda nada y devuelve el desglose.
"""
import difflib
import re
import unicodedata
import uuid
from collections import Counter
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import NamedTuple

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app import clock, proposals
from app.activity import SystemActor, log, phone_captured_at
from app.agenda import active_hold, event_on, expire_stale_holds, has_current_event, hours_left
from app.db import get_db
from app.models import (Appointment, AppointmentStatus, DateHold, DecorationCatalog, Event, EventStatus, EventType, Guest, HoldStatus, Lead, LeadSource, LeadStage, Location,
                        Quotation, QuotationStatus, TenantSettings, User, UserRole, WaContact)
from app.phones import to_e164
from app.pricing import Line, calculate
from app.routers import quotations as qr
from app.routers.business_rules import expire_due_quotations, get_rules
from app.routers.whatsapp import _tenant, signed_body
from app.schemas import QuotationCreate, QuotationUpdate
from app.tenant_settings import event_type_in, event_types_of, own_event_label, public_name, settings_of

internal = APIRouter(prefix="/api/v1/internal/whatsapp/tools", include_in_schema=False)
BOT = "Bot de WhatsApp"
VISIT_TITLE = "Visita al salón (agendada por WhatsApp)"
ALTERNATIVE_DAYS = 21  # si la fecha está ocupada, se buscan fechas libres cercanas (±3 semanas)


def _actor(db: Session, tenant_id: uuid.UUID, lead: Lead | None = None, label: str = BOT) -> SystemActor:
    """Quien firma las operaciones que el bot (o el cliente en B04) hace con las rutas de cotización: nunca un usuario."""
    return SystemActor(tenant_id=tenant_id, label=label)


def _lead(db: Session, tenant_id: uuid.UUID, lead_id: str) -> Lead:
    lead = db.get(Lead, uuid.UUID(lead_id))
    if lead is None or lead.tenant_id != tenant_id or lead.archived_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Lead no encontrado")
    return lead


def _missing(lead: Lead) -> list[str]:
    return [k for k, v in (("tipo de evento", lead.event_type), ("fecha", lead.tentative_date), ("invitados", lead.guest_count),
                           ("presupuesto", lead.budget)) if v is None]


def _offered(db: Session, lead: Lead, s: TenantSettings) -> bool:
    """¿La empresa hace el evento de este lead? Dejar de ofrecer un tipo no afecta a quien ya tiene propuesta, apartado o evento."""
    if lead.event_type is None or any(t["active"] for t in event_types_of(s) if t["code"] == lead.event_type.value):
        return True
    sent = select(Quotation.id).where(Quotation.lead_id == lead.id, Quotation.status.in_([QuotationStatus.SENT, QuotationStatus.ACCEPTED]))
    held = select(DateHold.id).where(DateHold.lead_id == lead.id, DateHold.status == HoldStatus.ACTIVE, DateHold.expires_at >= clock.now_utc())
    return has_current_event(db, lead) or db.scalar(sent.limit(1)) is not None or db.scalar(held.limit(1)) is not None


def _lead_out(db: Session, lead: Lead) -> dict:
    s = settings_of(db, lead.tenant_id)
    return {"lead_id": str(lead.id), "stage": lead.stage.value, "has_current_event": has_current_event(db, lead),
            "first_name": lead.first_name, "missing": _missing(lead),
            "event_type": lead.event_type.value if lead.event_type else None,
            "event_type_label": own_event_label(s, lead.event_type),
            "event_type_offered": _offered(db, lead, s), "guest_count": lead.guest_count,
            "tentative_date": lead.tentative_date.isoformat() if lead.tentative_date else None,
            "budget": str(lead.budget) if lead.budget is not None else None}


def _apply(db: Session, lead: Lead, args: dict) -> list[str]:
    """Solo datos válidos; un valor raro se ignora (el bot vuelve a preguntar)."""
    changes: list[str] = []
    if has_current_event(db, lead):
        return changes
    if args.get("event_type") in EventType.__members__ and (lead.event_type is None or args.get("corrects_type")):
        lead.event_type = EventType[args["event_type"]]
        changes.append("tipo de evento")
    if isinstance(args.get("guest_count"), int) and 1 <= args["guest_count"] <= 5000:
        lead.guest_count = args["guest_count"]
        changes.append("invitados")
    if args.get("tentative_date"):
        try:
            when = date.fromisoformat(str(args["tentative_date"]))
        except ValueError:
            when = None
        if when and when >= clock.tenant_today(db, lead.tenant_id):
            lead.tentative_date = when
            changes.append("fecha")
    if args.get("budget") is not None:
        try:
            budget = Decimal(str(args["budget"]))
        except InvalidOperation:
            budget = None
        if budget is not None and 0 < budget < Decimal("100000000"):
            lead.budget = budget
            changes.append("presupuesto")
    return changes


def _learn_phone(db: Session, tenant_id: uuid.UUID, phone: str) -> None:
    """Un cliente que llegó sin teléfono ya lo muestra: se completa en el lead de su conversación."""
    for lead in db.scalars(select(Lead).join(WaContact, WaContact.lead_id == Lead.id).where(
            WaContact.tenant_id == tenant_id, WaContact.phone == phone, Lead.phone.is_(None))).all():
        lead.phone = phone
        log(db, lead, None, "UPDATED", f"{BOT}: WhatsApp ya muestra su teléfono")
    db.flush()


def _choose(db: Session, leads: list[Lead], linked: set[uuid.UUID]) -> Lead | None:
    """En qué lead sigue la conversación de una persona que tiene varios: el del evento vigente, el que tiene propuesta, el que ya
    tenía la conversación y sigue abierto, o el más nuevo. Lo usan igual el teléfono y dos conversaciones que se juntan."""
    ids = [lead.id for lead in leads]
    events = set(db.scalars(select(Quotation.lead_id).join(Event, Event.quotation_id == Quotation.id)
                            .where(Quotation.lead_id.in_(ids), Event.status == EventStatus.CONFIRMED)))
    proposals_ = set(db.scalars(select(Quotation.lead_id).where(Quotation.lead_id.in_(ids),
                                                                Quotation.status.in_([QuotationStatus.SENT, QuotationStatus.ACCEPTED]))))

    def rank(lead: Lead):
        is_open = lead.stage not in (LeadStage.WON, LeadStage.LOST)
        return lead.id in events, is_open and lead.id in proposals_, is_open and lead.id in linked, lead.created_at

    return max(leads, key=rank, default=None)


def _lead_by_phone(db: Session, tenant_id: uuid.UUID, phone: str) -> Lead | None:
    """El lead de quien escribe desde ese teléfono: el de su conversación, aunque el vendedor le haya capturado otro número, o uno
    con ese teléfono."""
    linked = set(db.scalars(select(WaContact.lead_id).where(WaContact.tenant_id == tenant_id, WaContact.phone == phone, WaContact.lead_id.is_not(None))))
    return _choose(db, list(db.scalars(select(Lead).where(Lead.tenant_id == tenant_id, Lead.archived_at.is_(None),
                                                          Lead.id.in_(linked) | (Lead.phone == phone)))), linked)


def _join_leads(db: Session, contact: WaContact, extra_id: uuid.UUID) -> None:
    """WhatsApp mostró que dos conversaciones eran de la misma persona y cada una tenía su lead. Sigue uno, con los datos que solo
    traía el otro; el otro queda con una nota y el salón decide si lo archiva."""
    both = list(db.scalars(select(Lead).where(Lead.id.in_({contact.lead_id, extra_id} - {None}),
                                              Lead.tenant_id == contact.tenant_id, Lead.archived_at.is_(None))))
    lead = _choose(db, both, {contact.lead_id})
    if lead is None:
        return
    contact.lead_id = lead.id
    for extra in both:
        extra.phone = extra.phone or contact.phone
        if extra is lead:
            continue
        if not has_current_event(db, lead):
            for field in ("event_type", "guest_count", "tentative_date", "budget"):
                if getattr(lead, field) is None:
                    setattr(lead, field, getattr(extra, field))
        names = [" ".join(filter(None, (x.first_name, x.last_name))) for x in (lead, extra)]
        empty = db.scalar(select(Quotation.id).where(Quotation.lead_id == extra.id).limit(1)) is None
        log(db, lead, None, "UPDATED", f"{BOT}: es la misma persona que el lead «{names[1]}»; sus dos conversaciones quedaron aquí")
        log(db, extra, None, "UPDATED", f"{BOT}: es la misma persona que el lead «{names[0]}», donde sigue su conversación"
                                        + ("; este se puede archivar" if empty else ""))


def _lose_number(db: Session, contact: WaContact, phone: str, since: datetime) -> None:
    """Ese número ya es de otra persona: deja de estar en los leads y en las invitaciones de `contact`, que siguen en su conversación.
    Lo que se capturó después de que Meta avisó del cambio ya es de la otra persona."""
    of_others = select(WaContact.lead_id).where(WaContact.tenant_id == contact.tenant_id, WaContact.id != contact.id, WaContact.lead_id.is_not(None))
    for lead in db.scalars(select(Lead).where(Lead.tenant_id == contact.tenant_id, Lead.phone == phone,
                                              (Lead.id == contact.lead_id) | (Lead.id.not_in(of_others) & (phone_captured_at() < since)))).all():
        lead.phone = None
        log(db, lead, None, "UPDATED", f"{BOT}: cambió de número de WhatsApp y el {phone} ya es de otra persona; falta su teléfono nuevo")
    db.execute(_guests_of_tenant(contact).where(Guest.phone == phone, Guest.created_at < since).values(phone=None, wa_contact_id=contact.id))


def _guests_of_tenant(contact: WaContact):
    return (update(Guest).where(Guest.event_id.in_(select(Event.id).where(Event.tenant_id == contact.tenant_id)))
            .execution_options(synchronize_session=False))


def _show_number(db: Session, contact: WaContact, previous: dict[str, datetime], lead_ids: list[uuid.UUID]) -> None:
    """Esa persona escribe desde su número nuevo: se cambia en sus leads y en sus invitaciones."""
    for lead in db.scalars(select(Lead).where(Lead.id.in_(lead_ids), Lead.tenant_id == contact.tenant_id,
                                              Lead.phone.is_(None) | Lead.phone.in_(list(previous)))).all():
        lead.phone = contact.phone
        log(db, lead, None, "UPDATED", f"{BOT}: WhatsApp muestra su teléfono; se actualizó")
    for mine in (Guest.wa_contact_id == contact.id, *((Guest.phone == p) & (Guest.created_at < since) for p, since in previous.items())):
        already = select(Guest.event_id).where(Guest.phone == contact.phone)
        one_per_event = select(Guest.id).where(mine, Guest.event_id.not_in(already)).distinct(Guest.event_id).order_by(Guest.event_id, Guest.created_at, Guest.id)
        db.execute(_guests_of_tenant(contact).where(Guest.id.in_(one_per_event)).values(phone=contact.phone, wa_contact_id=None))


@internal.post("/settle-contact")
async def settle_contact(request: Request, db: Session = Depends(get_db)):
    """P-38: lo que WhatsApp enseñó de un contacto desde el último aviso: `lost` (su número ya es de otra persona, y desde cuándo se sabe
    que lo dejó), `merged_contacts` y `merged_leads` (eran varias conversaciones de la misma persona) y `shown` con `previous_phones` (ya muestra
    otro número). Un reintento deja los mismos datos."""
    body = await signed_body(request)
    tenant = _tenant(db, body["tenant_id"])
    args = body["args"]
    contact = db.scalar(select(WaContact).where(WaContact.id == uuid.UUID(args["contact_id"]), WaContact.tenant_id == tenant.id).with_for_update())
    if contact is None:  # se juntó con otro mientras tanto: el aviso va con el que quedó
        return {"ok": True}
    merged_leads = [uuid.UUID(x) for x in args.get("merged_leads", [])]
    for phone, since in args.get("lost", {}).items():
        if phone != contact.phone:
            _lose_number(db, contact, phone, datetime.fromisoformat(since))
    if merged := [uuid.UUID(x) for x in args.get("merged_contacts", [])]:
        db.execute(_guests_of_tenant(contact).where(Guest.wa_contact_id.in_(merged)).values(wa_contact_id=contact.id))
    if contact.phone:
        previous = {p: datetime.fromisoformat(since) for p, since in args.get("previous_phones", {}).items() if p != contact.phone}
        _show_number(db, contact, previous, [*filter(None, [contact.lead_id]), *merged_leads])
    for extra_id in merged_leads:
        _join_leads(db, contact, extra_id)
    db.commit()
    return {"ok": True}


@internal.post("/find-or-create-lead")
async def find_or_create_lead(request: Request, db: Session = Depends(get_db)):
    """Op §2.1: el lead se encuentra por teléfono E.164 o, si el cliente no lo muestra, por su contacto; si no existe, nace en NEW con origen WHATSAPP. Con los
    datos clave completos (tipo, fecha, invitados y presupuesto) pasa a QUALIFIED (etapa del SRS §4)."""
    body = await signed_body(request)
    tenant = _tenant(db, body["tenant_id"])
    args, contact, phone = body.get("args", {}), None, None
    if body.get("phone"):
        try:
            phone = to_e164(body["phone"])
        except ValueError:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Teléfono inválido")
        _learn_phone(db, tenant.id, phone)
        lead = _lead_by_phone(db, tenant.id, phone)
    else:
        contact = db.scalar(select(WaContact).where(WaContact.id == uuid.UUID(str(body.get("contact_id"))), WaContact.tenant_id == tenant.id)
                            .with_for_update()) if body.get("contact_id") else None
        if contact is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Falta el teléfono o el contacto")
        lead = db.scalar(select(Lead).where(Lead.id == contact.lead_id, Lead.archived_at.is_(None)))
    if lead is None:
        lead = Lead(tenant_id=tenant.id, phone=phone, first_name=(args.get("first_name") or "Contacto de WhatsApp")[:200],
                    stage=LeadStage.NEW, source=LeadSource.WHATSAPP)
        db.add(lead)
        db.flush()
        log(db, lead, None, "CREATED", f"{BOT}: registró el lead desde una conversación" + ("" if phone else "; WhatsApp no muestra su teléfono"))
    if contact is not None:
        contact.lead_id = lead.id  # aquí y no solo en el broker: si reintenta, encuentra este lead en vez de crear otro
    own_type = event_type_in(settings_of(db, tenant.id), str(args.get("text") or ""))
    changes = _apply(db, lead, {**args, "event_type": own_type.value} if own_type else args)
    if changes:
        log(db, lead, None, "UPDATED", f"{BOT}: actualizó {', '.join(changes)}")
    if not _missing(lead) and lead.stage in (LeadStage.NEW, LeadStage.CONTACTED):
        lead.stage = LeadStage.QUALIFIED
        log(db, lead, None, "STAGE_CHANGED", f"{BOT}: datos completos, pasa a QUALIFIED")
    db.commit()
    return {**_lead_out(db, lead), "tenant": public_name(tenant, settings_of(db, tenant.id)),
            "said_event_type": own_type.value if own_type else None, "today": clock.tenant_today(db, tenant.id).isoformat()}


def _free(db: Session, location: Location, day: date, lead_id: uuid.UUID | None) -> bool:
    expire_stale_holds(db, location.id, day)
    if event_on(db, location.id, day):
        return False
    hold = active_hold(db, location.id, day)
    return hold is None or hold.lead_id == lead_id


@internal.post("/check-availability")
async def check_availability(request: Request, db: Session = Depends(get_db)):
    """Op §2.1: confirma si la fecha está libre; si no, ofrece las fechas libres más cercanas."""
    body = await signed_body(request)
    tenant = _tenant(db, body["tenant_id"])
    args = body.get("args", {})
    day = date.fromisoformat(args["date"])
    guests = args.get("guest_count")
    lead_id = uuid.UUID(args["lead_id"]) if args.get("lead_id") else None
    every = db.scalars(select(Location).where(Location.tenant_id == tenant.id).order_by(Location.name)).all()
    locations = [loc for loc in every if not guests or not loc.banquet_capacity or loc.banquet_capacity >= guests]
    free = [{"location_id": str(loc.id), "name": loc.name, "banquet_capacity": loc.banquet_capacity}
            for loc in locations if _free(db, loc, day, lead_id)]
    alternatives: list[str] = []
    if not free:
        for delta in range(1, ALTERNATIVE_DAYS + 1):
            for d in (day - timedelta(days=delta), day + timedelta(days=delta)):
                if d >= clock.tenant_today(db, tenant.id) and any(_free(db, loc, d, lead_id) for loc in locations):
                    alternatives.append(d.isoformat())
            if len(alternatives) >= 3:
                break
    own = next(((h, loc) for loc in every if (h := active_hold(db, loc.id, day)) and h.lead_id == lead_id), None) if lead_id else None
    held = {"location_id": str(own[1].id), "name": own[1].name, "banquet_capacity": own[1].banquet_capacity,
            "hold_hours": hours_left(own[0].expires_at)} if own else None
    hold_hours = held["hold_hours"] if own and own[1] in locations else get_rules(db, tenant.id).tentative_hold_hours
    db.commit()  # apartados vencidos marcados
    return {"date": day.isoformat(), "free": free, "alternatives": alternatives[:3], "hold_hours": hold_hours, "held": held,
            "no_locations": not every, "max_capacity": None if locations else max((loc.banquet_capacity for loc in every), default=None)}


def _draft_quote(db: Session, lead: Lead, actor: User, day: date, location_id: uuid.UUID) -> Quotation:
    """La cotización en borrador del lead para esa fecha y recinto (la crea si no hay)."""
    q = db.scalar(select(Quotation).where(Quotation.lead_id == lead.id, Quotation.status.in_([QuotationStatus.DRAFT, QuotationStatus.SENT]))
                  .order_by(Quotation.created_at.desc()).limit(1))
    if q is None or (q.status == QuotationStatus.SENT and (q.event_date != day or q.location_id != location_id)):
        q = db.get(Quotation, qr.create_quotation(QuotationCreate(lead_id=lead.id), actor, db).id)
    if q.status == QuotationStatus.DRAFT and (q.event_date != day or q.location_id != location_id):
        qr.update_quotation(q.id, QuotationUpdate(event_date=day, location_id=location_id, guest_count=lead.guest_count), actor, db)
    return q


@internal.post("/hold-date")
async def hold_date(request: Request, db: Session = Depends(get_db)):
    """C01b: "Te lo aparto 48 h sin costo" → DATE_HOLD de la Fase 1 (sin anticipo, se libera solo)."""
    body = await signed_body(request)
    tenant = _tenant(db, body["tenant_id"])
    args = body.get("args", {})
    lead = _lead(db, tenant.id, args["lead_id"])
    location = db.get(Location, uuid.UUID(args["location_id"]))
    if location is None or location.tenant_id != tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Recinto no encontrado")
    if has_current_event(db, lead):
        raise HTTPException(status.HTTP_409_CONFLICT, "El evento de este cliente ya está confirmado")
    actor = _actor(db, tenant.id, lead)
    day = date.fromisoformat(args["date"])
    q = _draft_quote(db, lead, actor, day, location.id)
    qr.hold_date(q.id, actor, db)
    hold = active_hold(db, location.id, day)
    lead.preferred_location_id = location.id
    db.commit()
    return {"location": location.name, "date": day.isoformat(), "expires_at": hold.expires_at.isoformat() if hold else None,
            "quotation_id": str(q.id), "stage": lead.stage.value,
            "hold_hours": hours_left(hold.expires_at) if hold else get_rules(db, tenant.id).tentative_hold_hours}


@internal.post("/book-appointment")
async def book_appointment(request: Request, db: Session = Depends(get_db)):
    """Op §2.1: cita presencial o virtual; el lead pasa a APPOINTMENT (etapa del DEC)."""
    body = await signed_body(request)
    tenant = _tenant(db, body["tenant_id"])
    args = body.get("args", {})
    lead = _lead(db, tenant.id, args["lead_id"])
    when = datetime.fromisoformat(args["when"])
    if when.tzinfo is None:  # la hora que escribió el cliente es la del salón
        when = when.replace(tzinfo=clock.tenant_zone(db, tenant.id))
    if when <= clock.now_utc():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "La cita debe ser en el futuro")
    db.refresh(lead, with_for_update={"key_share": True})  # dos mensajes seguidos no crean dos citas
    appt = db.scalar(select(Appointment).where(
        Appointment.lead_id == lead.id, Appointment.title == VISIT_TITLE, Appointment.created_by.is_(None), Appointment.scheduled_at > clock.now_utc(),
        Appointment.status.in_([AppointmentStatus.SCHEDULED, AppointmentStatus.CONFIRMED])).order_by(Appointment.created_at.desc()).limit(1))
    if appt is not None and appt.scheduled_at == when:  # un reintento
        return {"appointment_id": str(appt.id), "when": when.isoformat(), "stage": lead.stage.value, "rescheduled": False}
    rescheduled = appt is not None
    if appt is None:
        location_id = uuid.UUID(args["location_id"]) if args.get("location_id") else lead.preferred_location_id
        appt = Appointment(tenant_id=tenant.id, lead_id=lead.id, location_id=location_id, title=VISIT_TITLE)
        db.add(appt)
    appt.scheduled_at, appt.status = when, AppointmentStatus.SCHEDULED
    if lead.stage in (LeadStage.NEW, LeadStage.CONTACTED, LeadStage.QUALIFIED):
        lead.stage = LeadStage.APPOINTMENT
    log(db, lead, None, "APPOINTMENT", f"{BOT}: {'cambió la' if rescheduled else 'agendó una'} visita {'al' if rescheduled else 'el'} "
                                       f"{when.astimezone(clock.tenant_zone(db, tenant.id)):%d/%m/%Y %H:%M}")
    db.commit()
    return {"appointment_id": str(appt.id), "when": when.isoformat(), "stage": lead.stage.value, "rescheduled": rescheduled}


def match_items(db: Session, tenant_id: uuid.UUID, names: list[str]) -> tuple[list[DecorationCatalog], list[str]]:
    """Insumos del catálogo por nombre aproximado (lo que dice el cliente); los que no se reconocen se regresan."""
    catalog = list(db.scalars(select(DecorationCatalog).where(DecorationCatalog.tenant_id == tenant_id, DecorationCatalog.archived_at.is_(None),
                                                              DecorationCatalog.available_in_quoter.is_(True))))
    by_name = {c.item_name.lower(): c for c in catalog}
    found: list[DecorationCatalog] = []
    unknown: list[str] = []
    for name in names[:10]:
        key = name.lower().strip()
        hit = next((c for n, c in by_name.items() if key and (key in n or n in key)), None)
        if hit is None:
            close = difflib.get_close_matches(key, list(by_name), n=1, cutoff=0.6)
            hit = by_name[close[0]] if close else None
        if hit is None:
            unknown.append(name)
        elif hit not in found:
            found.append(hit)
    return found, unknown


def _norm(text: str) -> list[str]:
    plain = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    return re.findall(r"[a-z0-9]{4,}", plain)


# Se dicen en cualquier pregunta de precio: una sola de estas no nombra un concepto ("un evento así", "por 5 horas", "fecha libre")
GENERIC_WORDS = {"evento", "eventos", "boda", "bodas", "fiesta", "fiestas", "salon", "jardin", "recinto", "lugar", "servicio", "personas", "invitados",
                 "persona", "invitado", "hora", "horas", "libre", "noche", "paquete", "precio", "costo", "total", "todo", "todos", "para", "como", "cada"}


class Named(NamedTuple):
    items: list[DecorationCatalog]
    choose: list[DecorationCatalog]  # el cliente nombró algo que está en varios conceptos ("barra libre")


def items_in_text(db: Session, tenant_id: uuid.UUID, text: str) -> Named:
    """Insumos que el cliente nombra en su mensaje: por una palabra que solo tiene ese insumo ("tiffany", "crossback")
    o por dos palabras de su nombre, desde la primera ("barra libre"). Palabras comunes a varios insumos ("silla") no bastan solas.
    Si otro insumo cubre más de lo que dijo, el de nombre parecido no entra ("copa de cristal" no trae el plato de cristal)."""
    catalog = list(db.scalars(select(DecorationCatalog).where(DecorationCatalog.tenant_id == tenant_id, DecorationCatalog.archived_at.is_(None),
                                                              DecorationCatalog.available_in_quoter.is_(True)).order_by(DecorationCatalog.item_name)))
    said = _norm(text)
    names = {c.id: _norm(c.item_name) for c in catalog}
    counts = Counter(word for name in names.values() for word in set(name))

    def in_order(c: DecorationCatalog) -> bool:
        at = [said.index(word) for word in names[c.id] if word in said]
        return at == sorted(at)

    def named(c: DecorationCatalog) -> bool:
        name, hits = names[c.id], set(names[c.id]) & set(said)
        return bool(hits) and (hits == set(name) or any(counts[w] == 1 and w not in GENERIC_WORDS for w in hits)
                               or (len(hits) >= 2 and not hits <= GENERIC_WORDS and name[0] in hits and in_order(c)))

    hits = {c.id: frozenset(names[c.id]) & set(said) for c in catalog if named(c)}
    found = [c for c in catalog if c.id in hits and not any(hits[c.id] < hits[o.id] for o in catalog if o.id in hits and in_order(o))]
    items, choose = [], []
    for c in found:
        same = [o for o in found if hits[o.id] == hits[c.id]]
        exact = [o for o in same if set(names[o.id]) == hits[o.id]]
        if len(same) == 1 or c in exact:
            items.append(c)
        elif not exact:
            choose.append(c)
    return Named(items, choose)


@internal.post("/estimate-quote")
async def estimate_quote(request: Request, db: Session = Depends(get_db)):
    """Guardarrail 2: TODA cifra del bot sale de aquí, del motor de reglas de la Fase 1 (no guarda nada)."""
    body = await signed_body(request)
    tenant = _tenant(db, body["tenant_id"])
    args = body.get("args", {})
    guests = int(args.get("guest_count") or 0) or None
    day = date.fromisoformat(args["date"]) if args.get("date") else None
    items, unknown = match_items(db, tenant.id, [str(n) for n in args.get("items", [])])
    if args.get("text"):
        named = items_in_text(db, tenant.id, str(args["text"])[:1000])
        if named.choose:  # sumar uno al azar, o todos, no es lo que pidió
            return {"ok": False, "unknown": unknown, "choose": [i.item_name for i in named.choose[:5]], "message": "Hay varios conceptos con ese nombre"}
        items += [i for i in named.items if i not in items]
    if not items:
        return {"ok": False, "unknown": unknown, "message": "Sin insumos reconocidos del catálogo"}
    lines, detail = [], []
    for it in items:
        qty = qr.suggested_quantity(it.charge_unit, guests)
        lines.append(Line(it.category.value, qty, it.unit_price))
        detail.append({"name": it.item_name, "quantity": str(qty), "total": str(lines[-1].total)})
    result = calculate(lines, get_rules(db, tenant.id), guests, day, None, today=clock.tenant_today(db, tenant.id))
    return {"ok": True, "items": detail, "unknown": unknown, "subtotal": str(result["subtotal"]), "total": str(result["total"]),
            "deposit": str(result["payments"][0]["amount"]), "deposit_percentage": str(result["payments"][0]["percentage"])}


@internal.post("/send-quotation")
async def send_quotation(request: Request, db: Session = Depends(get_db)):
    """La propuesta del lead (enviada por el ejecutivo) con su enlace firmado de B04. El PDF lo baja el broker aparte."""
    body = await signed_body(request)
    tenant = _tenant(db, body["tenant_id"])
    lead = _lead(db, tenant.id, body.get("args", {})["lead_id"])
    expire_due_quotations(db, tenant.id)
    sendable = select(Quotation).where(Quotation.lead_id == lead.id, Quotation.status.in_([QuotationStatus.SENT, QuotationStatus.ACCEPTED]))
    current = db.scalar(select(DateHold).where(DateHold.lead_id == lead.id, DateHold.status == HoldStatus.ACTIVE,
                                               DateHold.expires_at >= clock.now_utc()).order_by(DateHold.created_at.desc()).limit(1))
    if current:
        sendable = sendable.where(Quotation.event_date == current.hold_date, Quotation.location_id == current.location_id)
    q = db.scalar(sendable.order_by(Quotation.sent_at.desc()).limit(1))
    if q is None:
        return {"ok": False, "message": "El ejecutivo todavía no envía una cotización"}
    event_status = db.scalar(select(Event.status).where(Event.quotation_id == q.id))
    log(db, lead, None, "QUOTATION", f"{BOT}: mandó la cotización {q.quote_number} por WhatsApp")
    db.commit()
    return {"ok": True, "quotation_id": str(q.id), "folio": q.quote_number, "total": str(q.total),
            "valid_until": q.valid_until.isoformat() if q.valid_until else None, "proposal_url": proposals.public_url(q.id),
            "event_status": event_status.value if event_status else None,
            "date_passed": q.status == QuotationStatus.SENT and qr.date_passed(db, tenant.id, q.event_date)}


@internal.post("/handoff")
async def handoff(request: Request, db: Session = Depends(get_db)):
    """Guardarrail 5: el bot pasa la conversación a una persona; queda en la bitácora para el ejecutivo."""
    body = await signed_body(request)
    tenant = _tenant(db, body["tenant_id"])
    args = body.get("args", {})
    if args.get("lead_id"):
        lead = _lead(db, tenant.id, args["lead_id"])
        log(db, lead, None, "HANDOFF", f"{BOT}: pidió a una persona ({str(args.get('reason', 'sin motivo'))[:200]})")
        db.commit()
    return {"ok": True}
