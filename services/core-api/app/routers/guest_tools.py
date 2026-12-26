"""Sprint 11 · rutas internas firmadas para el broker (SPRINT11_DISENO §6.2): RSVP, notas, contexto y entrega.

El broker no escribe en GUESTS ni en INVITATIONS (PLAN_FASE3 §1): solo llama aquí. El RSVP toma FOR UPDATE sobre el
invitado y FOR SHARE sobre el evento, llama a `guest_flow.apply_tap` y guarda lo que decide.
"""
import logging
import uuid
from datetime import datetime
from typing import get_args

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app import arrivals, clock, guest_flow, modules, outgoing, passes, storage
from app.db import get_db
from app.event_tables import leave_full_table, lock_layout
from app.models import (Event, EventDetails, EventStatus, EventTable, EventType, Guest, Invitation, Lead, Location, Module, RsvpStatus, Tenant,
                        WaContact)
from app.routers.whatsapp import signed_body
from app.tenant_settings import brand_of, own_event_label, settings_of

log = logging.getLogger("core.guest_tools")
internal = APIRouter(prefix="/api/v1/internal/whatsapp/guests", include_in_schema=False)
PASS_URL_SECONDS = 24 * 3600  # Meta baja la imagen al enviar; el enlace no tiene que vivir más


EVENT_PHRASE = {EventType.BODA: "la boda", EventType.XV_ANOS: "la fiesta de XV años", EventType.CORPORATIVO: "el evento corporativo",
                EventType.ANIVERSARIO: "el aniversario"}


def event_phrase(db: Session, event: Event, host_names: str | None) -> str:
    """C05: "la boda de Camila y Andrés", o con el nombre que la empresa le puso. Sin los datos del evento (P-44) queda su título."""
    own = own_event_label(settings_of(db, event.tenant_id), event.event_type)
    if host_names and own:
        return f"el evento «{own}» de {host_names}"
    return f"{EVENT_PHRASE.get(event.event_type, 'el evento')} de {host_names}" if host_names else f"el evento «{event.title}»"


def not_found(what: str | dict = "Invitado no encontrado") -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, what)


def share_event(db: Session, event_id: uuid.UUID) -> Event:
    """FOR SHARE y datos frescos: el estado que se lee es el vigente hasta el commit, aunque la sesión ya tuviera el evento."""
    return db.scalar(select(Event).where(Event.id == event_id).with_for_update(read=True).execution_options(populate_existing=True))


def _would_take_a_seat(guest) -> bool:
    """Declinó pero conserva su mesa: si vuelve a confirmar, ocupa lugar en ella."""
    return guest.rsvp_status == RsvpStatus.DECLINED and guest.table_id is not None


def lock_guest(db: Session, guest_id: uuid.UUID) -> tuple[Guest, Event]:
    """FOR SHARE sobre el evento y FOR UPDATE sobre el invitado (§6.2): un toque a la vez por fila, y una cancelación
    (11b, FOR UPDATE del evento) queda antes o después, nunca en medio. Mismo orden que el croquis, la puerta y el envío de invitaciones."""
    row = db.execute(select(Guest.event_id, Guest.rsvp_status, Guest.table_id).where(Guest.id == guest_id)).first()
    if row is None:
        raise not_found()
    layout = _would_take_a_seat(row)
    while True:
        attempt = db.begin_nested()
        if layout:
            lock_layout(db, row.event_id)
        event = share_event(db, row.event_id)
        guest = db.scalar(select(Guest).where(Guest.id == guest_id).with_for_update().execution_options(populate_existing=True))
        if guest is None:
            raise not_found()
        if layout or not _would_take_a_seat(guest):
            attempt.commit()
            return guest, event
        attempt.rollback()  # cambió mientras se esperaba: suelta la fila y empieza por el croquis, que siempre va primero
        layout = True


def row_of(guest: Guest, invitation: Invitation | None) -> guest_flow.Row:
    return guest_flow.Row(guest.rsvp_status, guest.party_size, dict(guest.menu_counts or {}), guest.selected_menu,
                          invitation.qr_code_hash if invitation else None)


def table_number(db: Session, guest: Guest) -> int | None:
    return db.scalar(select(EventTable.number).where(EventTable.id == guest.table_id)) if guest.table_id else None


def counts_text(counts: dict, menu: list[dict]) -> str:
    """"Res ×3, Vegano ×1" (C03 · Q5), en el orden del menú."""
    order = [m["code"] for m in menu]
    label = {m["code"]: m["button"] for m in menu}
    return ", ".join(f"{label.get(c, c)} ×{counts[c]}" for c in sorted(counts, key=lambda c: order.index(c) if c in order else 99))


def _pass_messages(db: Session, guest: Guest, event: Event, details: EventDetails, token: str) -> list[dict]:
    """El marcador del pase → imagen (C03) + ubicación (Op §3.3 "mapa GPS de llegada", de locations.geo_coordinates).
    Lista vacía si el almacén no guarda la imagen: sin ella no sale nada, porque autorizar la ubicación marcaría el pase como enviado."""
    table = table_number(db, guest)
    table_text = f"Mesa {table}" if table else "Mesa por asignar"
    pases = "1 pase" if guest.party_size == 1 else f"{guest.party_size} pases"
    dishes = counts_text(guest.menu_counts, details.menu_options)
    png = passes.pass_image(token, guest.first_name, guest.party_size, dishes, table_text, event.title,
                            colors=brand_of(db.get(Tenant, event.tenant_id), settings_of(db, event.tenant_id)).palette)
    key = f"passes/{event.tenant_id}/{guest.id}.png"
    try:
        storage.put(key, png, "image/png")
    except Exception:
        log.exception("no se pudo guardar el pase %s", key)
        return []
    out = [{"image": {"url": storage.presign(key, "public", "get", PASS_URL_SECONDS),
                      "caption": f"{guest.first_name} · {pases} · {dishes} · {table_text}"}}]
    loc = db.get(Location, event.location_id)
    if loc is not None and loc.lat is not None:
        out.append({"location": {"latitude": float(loc.lat), "longitude": float(loc.lng), "name": loc.name, "address": loc.address or ""}})
    return out


def drawn_on_pass(db: Session, guest: Guest) -> dict:
    """Lo que la imagen lleva dibujado y puede cambiar después. Se lee con la fila tomada y viaja hasta authorize-send."""
    return {"pass_table": table_number(db, guest), "pass_party_size": guest.party_size}


def apply_and_save(db: Session, guest: Guest, event: Event, tap: guest_flow.RsvpTap, *, deadline_applies: bool = True) -> guest_flow.RsvpOutcome:
    """La transacción del RSVP: candados ya tomados por quien llama; aquí solo se decide (apply_tap) y se guarda."""
    details = db.get(EventDetails, event.id)
    if details is None:
        raise HTTPException(status.HTTP_409_CONFLICT, {"code": "EVENT_DETAILS_INCOMPLETE", "message": "El evento todavía no tiene sus datos"})
    invitation = db.scalar(select(Invitation).where(Invitation.guest_id == guest.id))
    if invitation is None:  # Q25: el salón confirma antes de mandar la invitación
        invitation = Invitation(guest_id=guest.id)
        db.add(invitation)
        db.flush()
    private = passes.ensure_tenant_keys(db, event.tenant_id)
    token = passes.sign(private, event.id, guest.id)
    out = guest_flow.apply_tap(row_of(guest, invitation), event, details, tap, clock.tenant_today(db, event.tenant_id),
                               arrivals.has_entered(db, guest.id), passes.qr_hash(token), deadline_applies=deadline_applies)
    now = clock.now_utc()
    if out.late_tap is not None:  # R8b: el router anota el intento en la misma transacción
        guest.late_rsvp_at, guest.late_rsvp_tap = now, out.late_tap
    new = out.row
    back = guest.rsvp_status == RsvpStatus.DECLINED and new.rsvp_status != RsvpStatus.DECLINED
    guest.rsvp_status, guest.menu_counts, guest.selected_menu = new.rsvp_status, dict(new.menu_counts), new.selected_menu
    if back:
        leave_full_table(db, guest)
    invitation.qr_code_hash = new.qr_code_hash
    if out.kind == "PASS":
        invitation.confirmed_at = now  # SRS §4: con cada CONFIRMED (Q2)
        invitation.pass_sent_at = None  # Q25: este pase todavía no sale; authorize-send (PASS) lo marca
    elif new.rsvp_status != RsvpStatus.CONFIRMED:
        invitation.confirmed_at = invitation.pass_sent_at = None
    db.flush()
    messages: list[dict] = []
    for m in out.messages:
        messages += (_pass_messages(db, guest, event, details, token) or [{"text": guest_flow.PASS_FAILED_TEXT}]) if m == guest_flow.PASS else [m]
    return guest_flow.RsvpOutcome(out.kind, out.reason, out.late_tap, new, tuple(messages))


OTHER_NUMBER_TEXT = "Esta invitación ahora está registrada con otro número. Contesta desde ese número o escríbeles a los anfitriones."


def _of_other_number(db: Session, tenant_id: uuid.UUID, invitation_id: uuid.UUID) -> bool:
    """La invitación es de este salón, pero quien toca no escribe desde su número: al invitado se le volvió a importar con otro."""
    return _serves_guests(db, tenant_id) and db.scalar(select(Invitation.id).join(Guest, Guest.id == Invitation.guest_id).join(
        Event, Event.id == Guest.event_id).where(Invitation.id == invitation_id, Event.tenant_id == tenant_id, Event.status == EventStatus.CONFIRMED)) is not None


@internal.post("/rsvp")
def rsvp(body: dict = Depends(signed_body), db: Session = Depends(get_db)):
    """`{tenant_id, phone | contact_id, tap}`: la invitación debe ser de ese tenant y de quien escribe."""
    try:
        tap = guest_flow.parse_tap(str(body.get("tap", "")))
        tenant_id = uuid.UUID(str(body["tenant_id"]))
    except (ValueError, KeyError):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Toque inválido")
    found = db.execute(select(Guest.id, Event.tenant_id).join(Invitation, Invitation.guest_id == Guest.id)
                       .join(Event, Event.id == Guest.event_id).where(Invitation.id == tap.invitation_id, Guest.writes(body))).first()
    if found is None or found.tenant_id != tenant_id or not _serves_guests(db, tenant_id):  # sin el módulo no se le contestaría
        if _of_other_number(db, tenant_id, tap.invitation_id):
            raise not_found({"code": "OTHER_NUMBER", "invitation_id": str(tap.invitation_id), "message": OTHER_NUMBER_TEXT})
        raise not_found("Invitación no encontrada")
    guest, event = lock_guest(db, found.id)
    out = apply_and_save(db, guest, event, tap)
    drawn = drawn_on_pass(db, guest)
    db.commit()
    # el broker autoriza la imagen del pase con este hash (purpose = PASS, R1) y dice qué lleva dibujado
    return {"kind": out.kind, "reason": out.reason, "messages": list(out.messages), "invitation_id": str(tap.invitation_id),
            "qr_code_hash": out.row.qr_code_hash, **drawn}


def _serves_guests(db: Session, tenant_id: uuid.UUID) -> bool:
    return modules.why_off(db.get(Tenant, tenant_id), Module.WHATSAPP_INVITADOS) is None


def guest_of(db: Session, tenant_id: uuid.UUID, sender: dict) -> Guest | None:
    """Q9: el invitado de un evento confirmado que todavía no pasa; si son varios, el más próximo al que lo invitaron.
    Una fila en la lista de otro evento, sin invitación, no le quita el pase del evento que sí lo invitó."""
    if not _serves_guests(db, tenant_id):
        return None  # sin el módulo nadie le contestaría: lo atiende el bot comercial
    today = clock.tenant_today(db, tenant_id)
    return db.scalar(select(Guest).join(Event, Event.id == Guest.event_id).outerjoin(Invitation, Invitation.guest_id == Guest.id)
                     .where(Event.tenant_id == tenant_id, Event.status == EventStatus.CONFIRMED, Guest.writes(sender), Event.event_date >= today)
                     .order_by(Invitation.id.is_(None), Event.event_date, Guest.id).limit(1))


def cancelled_invitation(db: Session, tenant_id: uuid.UUID, sender: dict) -> dict | None:
    """MrM 22/12/2026: el invitado de un evento cancelado que no es prospecto del salón recibe un aviso corto, sin crear un lead.
    Termina con el borrado P-45, que quita su teléfono."""
    if not _serves_guests(db, tenant_id):
        return None
    phone = sender.get("phone")
    if not phone and not sender.get("contact_id"):
        return None
    chat = WaContact.phone == phone if phone else WaContact.id == uuid.UUID(str(sender["contact_id"]))
    is_lead = (select(Lead.id).where(Lead.tenant_id == tenant_id, Lead.phone == phone, Lead.phone.is_not(None)).exists()
               | select(WaContact.id).where(WaContact.tenant_id == tenant_id, chat, WaContact.lead_id.is_not(None)).exists())
    row = db.execute(select(Invitation.id, Event, EventDetails.host_names).join(Guest, Guest.id == Invitation.guest_id).join(Event, Event.id == Guest.event_id)
                     .outerjoin(EventDetails, EventDetails.event_id == Event.id)
                     .where(Event.tenant_id == tenant_id, Event.status == EventStatus.CANCELLED, Guest.writes(sender), ~is_lead,
                            Invitation.sent_at.is_not(None) | (Guest.rsvp_status != RsvpStatus.PENDING))  # Q13: sabía que estaba invitado
                     .order_by(Event.cancelled_at.desc(), Guest.id).limit(1)).first()
    return None if row is None else {"invitation_id": str(row.id), "event": event_phrase(db, row.Event, row.host_names)}


NOTE_SAVED = {"HIGH_CHAIR": "silla para bebé"}


@internal.post("/notes")
def notes(body: dict = Depends(signed_body), db: Session = Depends(get_db)):
    """Q8: el broker ya clasificó. ALLERGY se agrega (separado por "; ") sin borrar; HIGH_CHAIR pone la silla."""
    kind = body.get("kind")
    detail = str(body.get("detail") or "").strip()[:120]
    if kind not in ("ALLERGY", "HIGH_CHAIR") or (kind == "ALLERGY" and not detail):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Nota inválida")
    found = guest_of(db, uuid.UUID(str(body["tenant_id"])), body)
    if found is None:
        raise not_found()
    guest, _ = lock_guest(db, found.id)
    if kind == "ALLERGY":
        guest.allergies = "; ".join(filter(None, [guest.allergies, detail]))[:1000]
    else:
        guest.needs_high_chair = True
    db.commit()
    return {"saved": detail if kind == "ALLERGY" else NOTE_SAVED[kind]}


def _iso(value) -> str | None:
    return (value.isoformat() if hasattr(value, "isoformat") else str(value)) if value is not None else None


@internal.post("/context")
def context(body: dict = Depends(signed_body), db: Session = Depends(get_db)):
    """Invitado, evento, EVENT_DETAILS, mesa y recinto para el bot de dudas (P-44). Sin invitado: `{guest: null}` (Q9),
    con `cancelled` si su evento se canceló."""
    tenant_id = uuid.UUID(str(body["tenant_id"]))
    guest = guest_of(db, tenant_id, body)
    if guest is None:
        cancelled = cancelled_invitation(db, tenant_id, body)
        return {"guest": None, **({"cancelled": cancelled} if cancelled else {})}
    event = db.get(Event, guest.event_id)
    details = db.get(EventDetails, event.id)
    loc = db.get(Location, event.location_id)
    return {
        "invitation_id": _iso(db.scalar(select(Invitation.id).where(Invitation.guest_id == guest.id))),
        "guest": {"id": str(guest.id), "first_name": guest.first_name, "table_number": table_number(db, guest),
                  "rsvp_status": guest.rsvp_status.value, "party_size": guest.party_size},
        "event": {"id": str(event.id), "title": event.title, "event_date": event.event_date.isoformat(),
                  "event_type": event.event_type.value if event.event_type else None},
        "details": None if details is None else {
            "host_names": details.host_names, "reception_time": _iso(details.reception_time), "dress_code": details.dress_code,
            "parking": details.parking, "menu_options": details.menu_options, "rsvp_deadline": _iso(details.rsvp_deadline)},
        "location": {"id": str(loc.id), "name": loc.name, "address": loc.address},
    }


@internal.post("/invitations/{invitation_id}/delivery")
def delivery(invitation_id: uuid.UUID, body: dict = Depends(signed_body), db: Session = Depends(get_db)):
    """SENT llena whatsapp_msg_id; DEAD borra sent_at (R3b: sent_at se escribe al autorizar, §8.2)."""
    if body.get("status") not in ("SENT", "DEAD"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Estado inválido")
    row = db.execute(select(Invitation, Event.tenant_id).join(Guest, Guest.id == Invitation.guest_id)
                     .join(Event, Event.id == Guest.event_id).where(Invitation.id == invitation_id).with_for_update(of=Invitation)).first()
    if row is None or str(row.tenant_id) != str(body.get("tenant_id")):
        raise not_found("Invitación no encontrada")
    invitation = row.Invitation
    if body["status"] == "SENT":
        invitation.whatsapp_msg_id = str(body.get("provider_message_id") or "")[:200] or None
    else:
        invitation.sent_at = None
    db.commit()
    return {"ok": True}


def _require_allowed(db: Session, event_id: uuid.UUID, purpose: guest_flow.Purpose) -> None:
    if not guest_flow.allows(share_event(db, event_id).status, purpose):
        raise HTTPException(status.HTTP_403_FORBIDDEN, {"code": "EVENT_NOT_OPEN", "message": "El evento no acepta este mensaje"})


def unmark_sent(db: Session, tenant_id: uuid.UUID, guest: dict, not_after: datetime | None = None) -> None:
    """La invitación o el pase no salió: sin su marca, B03 la vuelve a enviar y B01 ofrece "Reenviar pase" (Q25).
    `not_after`: cuándo se cobró el mensaje que falló; una marca posterior es de un reenvío y se queda."""
    column = {"INVITATION": "sent_at", "PASS": "pass_sent_at"}.get(guest.get("purpose", ""))
    if column:
        own = select(Guest.id).join(Event, Event.id == Guest.event_id).where(Event.tenant_id == tenant_id)
        newer = [getattr(Invitation, column) <= not_after] if not_after else []
        db.execute(update(Invitation).where(Invitation.id == uuid.UUID(str(guest["invitation_id"])), Invitation.guest_id.in_(own), *newer)
                   .values({column: None}))


OUTGOING_PURPOSES = {"survey_id": ("SURVEY", "ANSWER"), "notice_id": ("CANCEL_NOTICE",)}


def _authorize_outgoing(db: Session, tenant_id: uuid.UUID, key: str, row_id: str, purpose: guest_flow.Purpose) -> None:
    """Una encuesta y un aviso de cancelación por destinatario (B7): sent_at se revisa y se escribe bajo FOR UPDATE de la fila."""
    model = outgoing.MODELS[key]
    try:
        row = db.scalar(select(model).where(model.id == uuid.UUID(str(row_id))).with_for_update())
    except ValueError:
        row = None
    if row is None or row.tenant_id != tenant_id or purpose not in OUTGOING_PURPOSES[key]:
        raise not_found("Mensaje no encontrado")
    _require_allowed(db, row.event_id, purpose)
    if purpose != "ANSWER":
        outgoing.authorize(row)


def authorize_guest_message(db: Session, tenant_id: uuid.UUID, guest: dict) -> None:
    """authorize-send con kind = GUESTS (§6.2, §8.2): el evento bajo FOR SHARE en cada mensaje (R3); el pase solo si la
    fila sigue CONFIRMED con ese mismo hash (R1); la invitación escribe sent_at al autorizar (R3b). Sin commit.
    Con `survey_id` es la encuesta o la respuesta a uno de sus toques (C05); con `notice_id`, el aviso de cancelación (P-42)."""
    purpose = guest.get("purpose")
    if purpose not in get_args(guest_flow.Purpose):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Propósito inválido")
    for key in OUTGOING_PURPOSES:
        if guest.get(key):
            return _authorize_outgoing(db, tenant_id, key, guest[key], purpose)
    if purpose in ("SURVEY", "CANCEL_NOTICE"):
        raise not_found("Mensaje no encontrado")
    try:
        invitation_id = uuid.UUID(str(guest.get("invitation_id")))
    except ValueError:
        raise not_found("Invitación no encontrada")
    found = db.execute(select(Invitation.guest_id, Event.id, Event.tenant_id).join(Guest, Guest.id == Invitation.guest_id)
                       .join(Event, Event.id == Guest.event_id).where(Invitation.id == invitation_id)).first()
    if found is None or found.tenant_id != tenant_id:
        raise not_found("Invitación no encontrada")
    _require_allowed(db, found.id, purpose)
    if purpose == "PASS":
        g = db.scalar(select(Guest).where(Guest.id == found.guest_id).with_for_update(read=True))
        current = db.scalar(select(Invitation.qr_code_hash).where(Invitation.id == invitation_id))
        if g.rsvp_status != RsvpStatus.CONFIRMED or not current or current != guest.get("qr_code_hash"):
            raise HTTPException(status.HTTP_403_FORBIDDEN, {"code": "PASS_NOT_VALID", "message": "El pase ya no es el vigente"})
    if purpose == "PASS" and guest.get("part") != "MAP":  # la marca es de la imagen: la ubicación no la renueva
        # Q25: con el cupo revisado después (check_quota), sin cupo no se guarda: B01 la sigue mostrando "sin pase enviado"
        db.execute(update(Invitation).where(Invitation.id == invitation_id).values(
            pass_sent_at=clock.now_utc(), pass_table_number=guest["pass_table"] if "pass_table" in guest else table_number(db, g),
            pass_party_size=guest["pass_party_size"] if "pass_party_size" in guest else g.party_size))
    if purpose == "INVITATION":
        invitation = db.scalar(select(Invitation).where(Invitation.id == invitation_id).with_for_update())
        if invitation.sent_at is not None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, {"code": "ALREADY_SENT", "message": "La invitación ya salió"})
        invitation.sent_at, invitation.whatsapp_msg_id = clock.now_utc(), None  # este envío aún no está entregado
