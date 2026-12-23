"""Herramientas del bot comercial (Sprint 10): cliente firmado de las rutas internas del core-api.

find_or_create_lead, check_availability, hold_date, book_appointment, estimate_quote, send_quotation y handoff.
"""
from app import core_client


def _call(name: str, tenant_id: str, **args) -> dict:
    r = core_client._post(f"tools/{name}", {"tenant_id": tenant_id, "phone": None, "args": args})
    r.raise_for_status()  # error del core-api: el worker reintenta y, tras 5, va a la cola de fallidos
    return r.json()


def find_or_create_lead(tenant_id: str, phone: str | None, contact_id: str | None = None, **args) -> dict:
    """Por teléfono; sin él (cliente con nombre de usuario), por su contacto de WhatsApp."""
    who = {"phone": phone} if phone else {"phone": None, "contact_id": contact_id}
    r = core_client._post("tools/find-or-create-lead", {"tenant_id": tenant_id, **who, "args": args})
    r.raise_for_status()
    return r.json()


def settle_contact(tenant_id: str, contact_id: str, pending: dict) -> None:
    """Lo que WhatsApp enseñó de un contacto: su número cambió, o eran dos conversaciones de la misma persona con un lead cada una."""
    _call("settle-contact", tenant_id, contact_id=contact_id, **pending)


def check_availability(tenant_id: str, date: str, guest_count: int | None, lead_id: str) -> dict:
    return _call("check-availability", tenant_id, date=date, guest_count=guest_count, lead_id=lead_id)


def hold_date(tenant_id: str, lead_id: str, date: str, location_id: str) -> dict | None:
    """None si el core-api rechaza el apartado (409: la fecha ya no está libre; 422: ya pasó); no se reintenta."""
    r = core_client._post("tools/hold-date", {"tenant_id": tenant_id, "phone": None, "args": {"lead_id": lead_id, "date": date, "location_id": location_id}})
    if r.status_code in (409, 422):
        return None
    r.raise_for_status()
    return r.json()


def book_appointment(tenant_id: str, lead_id: str, when: str) -> dict | None:
    """`when` es la hora del salón, sin zona. None si ya pasó (422)."""
    r = core_client._post("tools/book-appointment", {"tenant_id": tenant_id, "phone": None, "args": {"lead_id": lead_id, "when": when}})
    if r.status_code == 422:
        return None
    r.raise_for_status()
    return r.json()


def estimate_quote(tenant_id: str, guest_count: int | None, date: str | None, text: str) -> dict:
    return _call("estimate-quote", tenant_id, guest_count=guest_count, date=date, text=text)


def send_quotation(tenant_id: str, lead_id: str) -> dict:
    return _call("send-quotation", tenant_id, lead_id=lead_id)


def handoff(tenant_id: str, lead_id: str | None, reason: str) -> dict:
    return _call("handoff", tenant_id, lead_id=lead_id, reason=reason)
