"""Cotizador · la fecha del evento no puede ser anterior a hoy en la zona del salón (Operativo §2.3) · issue #9."""
from datetime import timedelta

from sqlalchemy import select

from app.clock import DEFAULT_TIMEZONE, today_in
from app.models import Event, Quotation
from tests.test_leads import NEW_LEAD
from tests.test_quotations import Q, _add, setup  # noqa: F401

PASADA = "La fecha del evento ya pasó"


def _borrador(client, setup, phone, fecha):
    h = setup["h"]
    lead = client.post("/api/v1/crm/leads", json={**NEW_LEAD, "phone": phone, "guest_count": 50, "tentative_date": fecha, "preferred_location_id": setup["loc"]["id"]}, headers=h).json()
    qid = client.post(Q, json={"lead_id": lead["id"]}, headers=h).json()["id"]
    _add(client, h, qid, setup["items"]["REN"], "1")
    return qid


def test_patch_rechaza_una_fecha_pasada(client, setup):
    qid = _borrador(client, setup, "5215510000091", (today_in(DEFAULT_TIMEZONE) + timedelta(days=30)).isoformat())
    ayer = (today_in(DEFAULT_TIMEZONE) - timedelta(days=1)).isoformat()
    r = client.patch(f"{Q}/{qid}", json={"event_date": ayer}, headers=setup["h"])
    assert r.status_code == 422
    assert r.json()["detail"] == PASADA


def test_patch_acepta_hoy(client, setup):
    qid = _borrador(client, setup, "5215510000092", (today_in(DEFAULT_TIMEZONE) + timedelta(days=30)).isoformat())
    hoy = today_in(DEFAULT_TIMEZONE).isoformat()
    assert client.patch(f"{Q}/{qid}", json={"event_date": hoy}, headers=setup["h"]).status_code == 200


def test_enviar_rechaza_un_borrador_con_fecha_pasada(client, setup):
    qid = _borrador(client, setup, "5215510000093", "2025-03-15")
    r = client.post(f"{Q}/{qid}/send", headers=setup["h"])
    assert r.status_code == 422
    assert r.json()["detail"] == PASADA


def test_el_anticipo_no_confirma_un_evento_con_fecha_ya_pasada(client, setup, db):
    h = setup["h"]
    qid = _borrador(client, setup, "5215510000094", (today_in(DEFAULT_TIMEZONE) + timedelta(days=30)).isoformat())
    assert client.post(f"{Q}/{qid}/send", headers=h).status_code == 200
    assert client.post(f"{Q}/{qid}/accept", headers=h).status_code == 200
    q = db.scalar(select(Quotation).where(Quotation.id == qid))
    q.event_date = today_in(DEFAULT_TIMEZONE) - timedelta(days=1)
    db.commit()
    r = client.post(f"{Q}/{qid}/payments", json={"kind": "DEPOSIT", "amount": "100000"}, headers=h)
    assert r.status_code == 422
    assert r.json()["detail"] == PASADA
    assert db.scalar(select(Event).where(Event.quotation_id == q.id)) is None
