"""#68 · A03: la ficha del lead refleja el estado real de su evento (Operativo §2.6 · P-42, P-43)."""
import uuid

import pytest
from sqlalchemy import select

from app import clock
from app.models import Event, EventStatus, Quotation
from tests.test_sprint10 import _sent_quotation, env  # noqa: F401  (fixture)


def _confirmed(client, env, db):
    lead, q = _sent_quotation(client, env)
    client.post(f"/api/v1/quotations/{q['id']}/accept", headers=env["h"])
    paid = client.post(f"/api/v1/quotations/{q['id']}/payments",
                       json={"kind": "DEPOSIT", "amount": q["breakdown"]["payments"][0]["amount"]}, headers=env["h"])
    assert paid.status_code == 201, paid.text
    return lead["lead_id"], q, db.scalar(select(Event).where(Event.quotation_id == uuid.UUID(q["id"])))


def _finish(db, event, status):
    now = clock.now_utc()
    event.status = status
    if status == EventStatus.CANCELLED:
        event.cancelled_at = now
    else:
        event.closed_at, event.closure_json, event.survey_due_at = now, {}, now
    db.commit()


def _lead(client, env, lead_id):
    return client.get(f"/api/v1/crm/leads/{lead_id}", headers=env["h"]).json()


@pytest.mark.parametrize("status", [EventStatus.CANCELLED, EventStatus.CLOSED])
def test_el_api_del_lead_da_el_estado_real_del_evento(client, env, db, status):
    lead_id, _, event = _confirmed(client, env, db)
    assert _lead(client, env, lead_id).get("event") == {"id": str(event.id), "status": "CONFIRMED"}
    _finish(db, event, status)
    assert _lead(client, env, lead_id)["event"]["status"] == status.value


@pytest.mark.parametrize("status", [EventStatus.CANCELLED, EventStatus.CLOSED])
def test_con_el_evento_terminado_no_se_reenvia_acceso_ni_se_manda_la_propuesta(client, env, db, status):
    lead_id, q, event = _confirmed(client, env, db)
    _finish(db, event, status)
    sent = len(env["jobs"])
    for url in (f"/api/v1/leads/{lead_id}/host-access/resend", f"/api/v1/whatsapp/quotations/{q['id']}/send"):
        r = client.post(url, headers=env["h"])
        assert r.status_code == 409 and "evento" in r.json()["detail"].lower(), (url, r.text)
    assert len(env["jobs"]) == sent


def test_cancelado_con_cotizacion_aceptada_nueva_vuelve_a_pedir_anticipo(client, env, db):
    lead_id, q, event = _confirmed(client, env, db)
    _finish(db, event, EventStatus.CANCELLED)
    assert _lead(client, env, lead_id).get("deposit_quotation_id", "sin campo") is None
    new = client.post("/api/v1/quotations", json={"lead_id": lead_id}, headers=env["h"]).json()
    client.post(f"/api/v1/quotations/{new['id']}/items", json={"catalog_item_id": env["items"][0]["id"], "quantity": "250"}, headers=env["h"])
    assert client.post(f"/api/v1/quotations/{new['id']}/send", headers=env["h"]).status_code == 200
    assert client.post(f"/api/v1/quotations/{new['id']}/accept", headers=env["h"]).status_code == 200
    db.expire_all()
    assert db.get(Quotation, uuid.UUID(q["id"])).status.value == "ACCEPTED"
    assert _lead(client, env, lead_id)["deposit_quotation_id"] == new["id"]
