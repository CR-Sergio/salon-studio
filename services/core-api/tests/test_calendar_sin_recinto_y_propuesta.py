"""A04 · issue #105: el apartado muestra la propuesta del cliente y las citas sin recinto se ven · Operativo §1.1, §2.1, §2.3."""
import uuid
from datetime import datetime, timedelta, timezone

from app.models import Appointment, Quotation
from tests.test_commercial_flow import DAY, Q, env  # noqa: F401


def _calendar(client, h, month):
    return client.get(f"/api/v1/calendar?month={month}", headers=h).json()


def _hold_after_newer_draft(client, h, lead, q):
    assert client.post(f"{Q}/{q['id']}/hold", headers=h).status_code == 200
    assert client.post(Q, json={"lead_id": lead["id"]}, headers=h).status_code == 201
    [hold] = [e for loc in _calendar(client, h, DAY[:7])["locations"] for e in loc["entries"] if e["kind"] == "HOLD"]
    return hold


def test_el_apartado_muestra_la_propuesta_aceptada_y_no_un_borrador_nuevo(client, env):  # noqa: F811
    lead, q = env["quotation"]("Ana")
    accepted = client.post(f"{Q}/{q['id']}/accept", headers=env["h"]).json()
    hold = _hold_after_newer_draft(client, env["h"], lead, q)
    assert (hold["quotation_id"], hold["total"]) == (q["id"], accepted["total"])
    assert hold["deposit_required"] == accepted["breakdown"]["payments"][0]["amount"]


def test_el_apartado_muestra_la_propuesta_enviada_y_no_un_borrador_nuevo(client, env):  # noqa: F811
    lead, q = env["quotation"]("Ana")
    hold = _hold_after_newer_draft(client, env["h"], lead, q)
    assert (hold["quotation_id"], hold["total"]) == (q["id"], q["total"])


def test_la_cita_sin_recinto_aparece_en_el_calendario(client, env, db):  # noqa: F811
    lead, q = env["quotation"]("Ana", send=False)
    tenant_id = db.get(Quotation, uuid.UUID(q["id"])).tenant_id
    when = datetime.now(timezone.utc).replace(day=15, hour=18) + timedelta(days=60)
    db.add(Appointment(tenant_id=tenant_id, lead_id=uuid.UUID(lead["id"]), title="Degustación", scheduled_at=when))
    db.commit()
    cal = _calendar(client, env["h"], when.strftime("%Y-%m"))
    assert [(e["kind"], e["title"]) for e in cal.get("unassigned", [])] == [("APPOINTMENT", "Degustación")]
    assert all(not loc["entries"] for loc in cal["locations"])


def test_el_apartado_ignora_la_propuesta_de_un_evento_cancelado(client, env):  # noqa: F811
    lead, q = env["quotation"]("Ana")
    accepted = client.post(f"{Q}/{q['id']}/accept", headers=env["h"]).json()
    deposit = {"kind": "DEPOSIT", "amount": accepted["breakdown"]["payments"][0]["amount"]}
    event_id = client.post(f"{Q}/{q['id']}/payments", json=deposit, headers=env["h"]).json()["event_id"]
    assert client.post(f"/api/v1/events/{event_id}/cancel", json={"reason": "x"}, headers=env["h_admin"]).status_code == 200
    again = client.post(Q, json={"lead_id": lead["id"]}, headers=env["h"]).json()
    assert client.post(f"{Q}/{again['id']}/hold", headers=env["h"]).status_code == 200
    [hold] = [e for loc in _calendar(client, env["h"], DAY[:7])["locations"] for e in loc["entries"] if e["kind"] == "HOLD"]
    assert hold["quotation_id"] == again["id"]
