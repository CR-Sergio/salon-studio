"""La única transición de la fila del invitado (SPRINT11_DISENO §4 y §8, P-47, Q2, Q3, Q5, Q20, Q22, Q24-Q26). Pura: sin I/O.

El router toma los candados, llama a `apply_tap`, guarda `outcome.row` y manda `outcome.messages`. Nadie más escribe
`rsvp_status`, `menu_counts`, `selected_menu` ni `qr_code_hash`, salvo `edit_party` (el PATCH de B03) con la misma regla.
Orden de los rechazos: EVENT_NOT_OPEN, RSVP_CLOSED y ALREADY_CHECKED_IN.
"""
import re
import uuid
from dataclasses import dataclass, replace
from datetime import date
from typing import Literal, Mapping

from app.models import EventStatus, LateTap, RsvpStatus

CLOSED_TEXT = "La fecha para confirmar ya pasó. Escríbele a los anfitriones."  # Q3 (MrM 21/11/2026)
NOT_OPEN_TEXT = {EventStatus.CANCELLED: "Este evento fue cancelado; si tienes dudas, escribe al salón",  # Q12 (MrM 21/11/2026)
                 EventStatus.CLOSED: "Este evento ya terminó. ¡Gracias por acompañarnos!"}  # Q33 (MrM 22/11/2026)
CHECKED_IN_TEXT = "Alguien de tu grupo ya entró al evento, así que tu respuesta ya no cambia. Tu pase sigue sirviendo para los demás."
CHECKED_IN_WITHOUT_PASS_TEXT = "Alguien de tu grupo ya entró al evento. Los demás pueden dar su nombre en la entrada."  # entró a mano sin confirmar
NOTES_TEXT = "Si tienes alguna alergia o necesitas silla para bebé, escríbelo aquí."  # PLAN_FASE3 §4 (MrM 14/11/2026)
PASS_FAILED_TEXT = ("Tu asistencia quedó confirmada, pero por ahora no pudimos generar tu pase con el código QR. "
                    "Toca *Confirmar asistencia* más tarde para recibirlo.")  # Q25
BUTTONS_PER_MESSAGE = 3  # Q4: botones de respuesta, hasta 3 por mensaje (límite de Meta)
PASS = {"pass": True}  # el router lo cambia por la imagen del pase y la ubicación


# ---------- toques: una unión cerrada, parseada en la frontera ----------
@dataclass(frozen=True)
class Confirm:
    invitation_id: uuid.UUID


@dataclass(frozen=True)
class Decline:
    invitation_id: uuid.UUID


@dataclass(frozen=True)
class PickDish:  # toque 2: el platillo de TODA la fila
    invitation_id: uuid.UUID
    code: str


@dataclass(frozen=True)
class MovePerson:  # Q22, opcional después del pase: una persona pasa al platillo `code`
    invitation_id: uuid.UUID
    code: str


RsvpTap = Confirm | Decline | PickDish | MovePerson
_TAP = re.compile(r"^rsvp:(si|no|plato|mover):([0-9a-f-]{36})(?::([A-Z0-9_]{1,20}))?$")


def parse_tap(button_id: str) -> RsvpTap:
    """`rsvp:si:<id>`, `rsvp:no:<id>`, `rsvp:plato:<id>:<código>` o `rsvp:mover:<id>:<código>`. Lanza ValueError."""
    m = _TAP.match(button_id or "")
    if not m:
        raise ValueError("No es un toque de RSVP")
    verb, inv, code = m.group(1), uuid.UUID(m.group(2)), m.group(3)
    if (verb in ("plato", "mover")) != (code is not None):
        raise ValueError("No es un toque de RSVP")
    return {"si": lambda: Confirm(inv), "no": lambda: Decline(inv), "plato": lambda: PickDish(inv, code),
            "mover": lambda: MovePerson(inv, code)}[verb]()


def tap_id(t: RsvpTap) -> str:
    match t:
        case Confirm(): return f"rsvp:si:{t.invitation_id}"
        case Decline(): return f"rsvp:no:{t.invitation_id}"
        case PickDish(): return f"rsvp:plato:{t.invitation_id}:{t.code}"
        case MovePerson(): return f"rsvp:mover:{t.invitation_id}:{t.code}"


# ---------- la fila ----------
@dataclass(frozen=True)
class Row:
    rsvp_status: RsvpStatus
    party_size: int
    menu_counts: Mapping[str, int]
    selected_menu: str | None
    qr_code_hash: str | None


def invariant_holds(r: Row) -> bool:
    """R1 + R6: CONFIRMED ⇔ hay pase y el reparto suma los pases; sin CONFIRMED, ni pase ni reparto."""
    if r.rsvp_status == RsvpStatus.CONFIRMED:
        return r.qr_code_hash is not None and sum(r.menu_counts.values()) == r.party_size and all(v > 0 for v in r.menu_counts.values())
    return r.qr_code_hash is None and not r.menu_counts and r.selected_menu is None


Kind = Literal["SHOW_DISHES", "PASS", "RESEND_PASS", "DISH_MOVED", "DECLINED", "REFUSED"]
Reason = Literal["EVENT_NOT_OPEN", "RSVP_CLOSED", "ALREADY_CHECKED_IN", "UNKNOWN_DISH", "NOBODY_LEFT_TO_MOVE"]


@dataclass(frozen=True)
class RsvpOutcome:
    kind: Kind
    reason: Reason | None
    late_tap: LateTap | None  # Q3: con RSVP_CLOSED, el router lo guarda en guests.late_rsvp_*
    row: Row
    messages: tuple[dict, ...]  # {"text", "buttons"?} o PASS


Purpose = Literal["INVITATION", "DISHES", "PASS", "ANSWER", "CANCEL_NOTICE", "SURVEY"]
ALLOWED: Mapping[EventStatus, frozenset[Purpose]] = {  # la única regla de qué sale según el estado (SPRINT11B_DISENO §3, B1 y B2)
    EventStatus.CONFIRMED: frozenset({"INVITATION", "DISHES", "PASS", "ANSWER"}),
    EventStatus.CLOSED: frozenset({"SURVEY", "ANSWER"}),
    EventStatus.CANCELLED: frozenset({"CANCEL_NOTICE", "ANSWER"}),
}


def allows(status: EventStatus, purpose: Purpose) -> bool:
    return purpose in ALLOWED[status]


def _menu(details) -> list[dict]:
    return list(details.menu_options or [])


def _button(details, code: str) -> str:
    return next((m["button"] for m in _menu(details) if m["code"] == code), code)


def _chunks(text: str, more: str, buttons: list[dict]) -> tuple[dict, ...]:
    """Botones de 3 en 3: el primer mensaje lleva el texto y los demás `more` (Q4)."""
    return tuple({"text": text if i == 0 else more, "buttons": buttons[i:i + BUTTONS_PER_MESSAGE]}
                 for i in range(0, len(buttons), BUTTONS_PER_MESSAGE))


def dish_messages(inv: uuid.UUID, details) -> tuple[dict, ...]:
    buttons = [{"id": tap_id(PickDish(inv, m["code"])), "title": m["button"]} for m in _menu(details)]
    return _chunks("¡Qué gusto! Elige el platillo:", "Más platillos:", buttons)


def _counts_text(counts: Mapping[str, int], details) -> str:
    order = [m["code"] for m in _menu(details)]
    return ", ".join(f"{counts[c]} {_button(details, c)}" for c in sorted(counts, key=lambda c: order.index(c) if c in order else 99))


def _refused(r: Row, reason: Reason, text: str, late: LateTap | None = None, extra: tuple[dict, ...] = ()) -> RsvpOutcome:
    return RsvpOutcome("REFUSED", reason, late, r, ({"text": text}, *extra))


LATE = {Confirm: LateTap.CONFIRM, Decline: LateTap.DECLINE, PickDish: LateTap.DISH, MovePerson: LateTap.MOVE}


def apply_tap(r: Row, event, details, tap: RsvpTap, today: date, checked_in: bool, pass_hash: str, *,
              deadline_applies: bool = True) -> RsvpOutcome:
    """La tabla del §8. `today` = clock.tenant_today (Q3); `checked_in` congela la respuesta (Q20); `pass_hash` es el hash
    del token determinista sign(evento, invitado), así que volver a confirmar da el mismo pase (R2b).
    `deadline_applies=False` solo para la acción manual de B03 (Q25)."""
    confirmed = r.rsvp_status == RsvpStatus.CONFIRMED
    if event.status != EventStatus.CONFIRMED:
        return _refused(r, "EVENT_NOT_OPEN", NOT_OPEN_TEXT[event.status])
    if isinstance(tap, Confirm) and confirmed:  # Q24 y Q20: reenviar el pase no cambia nada
        return RsvpOutcome("RESEND_PASS", None, None, r, (PASS,))
    deadline = details.rsvp_deadline
    if deadline_applies and deadline is not None and today > deadline:
        return _refused(r, "RSVP_CLOSED", CLOSED_TEXT, LATE[type(tap)])
    if checked_in:
        return _refused(r, "ALREADY_CHECKED_IN", CHECKED_IN_TEXT if confirmed else CHECKED_IN_WITHOUT_PASS_TEXT)
    match tap:
        case Confirm():
            return RsvpOutcome("SHOW_DISHES", None, None, r, dish_messages(tap.invitation_id, details))
        case Decline():
            row = Row(RsvpStatus.DECLINED, r.party_size, {}, None, None)
            text = "Gracias por avisarnos. Si cambias de opinión, toca *Confirmar asistencia* en la invitación."
            return RsvpOutcome("DECLINED", None, None, row, ({"text": text},))
        case PickDish(code=code) if code not in {m["code"] for m in _menu(details)}:
            return _refused(r, "UNKNOWN_DISH", "Ese platillo ya no está en el menú.", extra=dish_messages(tap.invitation_id, details))
        case PickDish(code=code):
            row = Row(RsvpStatus.CONFIRMED, r.party_size, {code: r.party_size}, code, pass_hash)
            messages = (PASS, {"text": NOTES_TEXT})
            if r.party_size > 1:  # Q22: reparto opcional, un toque por persona
                others = [{"id": tap_id(MovePerson(tap.invitation_id, m["code"])), "title": m["button"]}
                          for m in _menu(details) if m["code"] != code]
                text = (f"Pedimos *{_button(details, code)}* para los {r.party_size}. "
                        "Si alguien quiere otro platillo, toca el suyo, una vez por persona.")
                messages += _chunks(text, "Más platillos:", others)
            return RsvpOutcome("PASS", None, None, row, messages)
        case MovePerson(code=code) if code not in {m["code"] for m in _menu(details)}:
            return _refused(r, "UNKNOWN_DISH", "Ese platillo ya no está en el menú.")
        case MovePerson(code=code):
            group = r.selected_menu
            if not confirmed or group is None or r.menu_counts.get(group, 0) == 0:
                who = f"*{_button(details, group)}*" if group else "el platillo del grupo"
                return _refused(r, "NOBODY_LEFT_TO_MOVE", f"Ya no queda nadie con {who} para cambiar.")
            counts = dict(r.menu_counts)
            if code != group:
                counts[group] -= 1
                counts[code] = counts.get(code, 0) + 1
                counts = {c: n for c, n in counts.items() if n > 0}
            row = replace(r, menu_counts=counts)
            return RsvpOutcome("DISH_MOVED", None, None, row, ({"text": f"Anotado: {_counts_text(counts, details)}"},))


class EditRefused(ValueError):
    """El PATCH de B03 no cuadra con la regla de la fila (código en el mensaje)."""


def edit_party(r: Row, party_size: int, menu_counts: Mapping[str, int] | None, menu_options: list[dict], *, checked_in: bool) -> Row:
    """PATCH de B03 (§6.1): pases y reparto. Con CONFIRMED el reparto debe sumar los pases (R6, REPARTE_AL_CAMBIAR_PASES);
    sin CONFIRMED no hay reparto. Después de la primera entrada nada cambia (Q20, Q26). El QR no cambia: N no va en el token."""
    counts = dict(r.menu_counts) if menu_counts is None else {c: int(n) for c, n in menu_counts.items() if int(n) != 0}
    if checked_in and (party_size != r.party_size or counts != dict(r.menu_counts)):
        raise EditRefused("ALREADY_CHECKED_IN")
    if any(n < 0 for n in counts.values()):
        raise EditRefused("MENU_COUNTS_MISMATCH")
    if set(counts) - {m["code"] for m in menu_options}:
        raise EditRefused("UNKNOWN_DISH")
    if r.rsvp_status != RsvpStatus.CONFIRMED:
        if counts:
            raise EditRefused("MENU_COUNTS_MISMATCH")
        return replace(r, party_size=party_size)
    if sum(counts.values()) != party_size:
        raise EditRefused("MENU_COUNTS_MISMATCH")
    group = r.selected_menu if r.selected_menu in counts else max(counts, key=counts.get)
    return replace(r, party_size=party_size, menu_counts=counts, selected_menu=group)
