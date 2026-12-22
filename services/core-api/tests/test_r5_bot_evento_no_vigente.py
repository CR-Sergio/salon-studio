"""#65 · P-42: el lead se queda en WON al cancelar o cerrar; el bot distingue un evento CONFIRMED de haber sido cliente."""
import uuid
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import func, select

from app import proposals
from app.clock import DEFAULT_TIMEZONE, now_utc, today_in
from app.models import DateHold, Event, EventStatus, HoldStatus, Lead, LeadStage, Quotation
from app.routers import closure
from tests.test_sprint10 import DAY, PHONE, _sent_quotation, env, tool  # noqa: F401  (fixture)

NEW_DAY = (today_in(DEFAULT_TIMEZONE) + timedelta(days=260)).isoformat()


def _confirmed(client, env, db):
    lead, q = _sent_quotation(client, env)
    client.post(f"/api/v1/public/proposals/{proposals.sign(uuid.UUID(q['id']))}/accept", json={"accept_terms": True})
    r = client.post(f"/api/v1/quotations/{q['id']}/payments",
                    json={"kind": "DEPOSIT", "amount": q["breakdown"]["payments"][0]["amount"]}, headers=env["h"])
    assert r.status_code == 201, r.text
    return lead, q, db.scalar(select(Event).where(Event.quotation_id == uuid.UUID(q["id"])))


def _data(client, env, **args):
    return tool(client, "find-or-create-lead", env["tid"], PHONE, **args).json()


def test_con_evento_confirmado_todo_sigue_igual(client, env, db):
    lead, _, _ = _confirmed(client, env, db)
    out = _data(client, env, tentative_date=NEW_DAY)
    assert (out["has_current_event"], out["stage"], out["tentative_date"]) == (True, "WON", DAY)
    r = tool(client, "hold-date", env["tid"], lead_id=lead["lead_id"], date=NEW_DAY, location_id=env["loc"]["id"])
    assert r.status_code == 409, r.text


@pytest.mark.parametrize("ending", [EventStatus.CANCELLED, EventStatus.CLOSED])
def test_sin_evento_vigente_da_datos_y_aparta_otra_fecha_una_sola_vez(client, env, db, monkeypatch, ending):
    lead, q, event = _confirmed(client, env, db)
    if ending == EventStatus.CANCELLED:
        monkeypatch.setattr(closure, "_signed_post", lambda path, payload, timeout=30: httpx.Response(
            202, json={"ok": True, "host_error": None}, request=httpx.Request("POST", "http://broker" + path)))
        assert client.post(f"/api/v1/events/{event.id}/cancel", json={"reason": "Cambio de planes"}, headers=env["h"]).status_code == 200
    else:
        event.status, event.closed_at, event.closure_json, event.survey_due_at = ending, now_utc(), {}, now_utc()
        db.commit()

    out = _data(client, env, tentative_date=NEW_DAY, guest_count=180)
    assert (out.get("has_current_event"), out["stage"], out["tentative_date"], out["guest_count"]) == (False, "WON", NEW_DAY, 180)
    assert out["lead_id"] == lead["lead_id"]

    old = tool(client, "send-quotation", env["tid"], lead_id=lead["lead_id"]).json()
    assert (old["folio"], old["event_status"]) == (q["quote_number"], ending.value)

    held = [tool(client, "hold-date", env["tid"], lead_id=lead["lead_id"], date=NEW_DAY, location_id=env["loc"]["id"]) for _ in range(2)]
    assert [r.status_code for r in held] == [200, 200], held[0].text
    assert held[0].json()["quotation_id"] == held[1].json()["quotation_id"] != q["id"]
    db.expire_all()
    lead_id = uuid.UUID(lead["lead_id"])
    active = select(func.count()).select_from(DateHold).where(DateHold.lead_id == lead_id, DateHold.status == HoldStatus.ACTIVE)
    assert db.scalar(active) == 1
    assert db.get(Lead, lead_id).stage == LeadStage.WON
    assert db.scalar(select(func.count()).select_from(Lead).where(Lead.phone == PHONE)) == 1

    new = db.get(Quotation, uuid.UUID(held[0].json()["quotation_id"]))
    client.post(f"/api/v1/quotations/{new.id}/items", json={"catalog_item_id": env["items"][0]["id"], "quantity": "180"}, headers=env["h"])
    assert client.post(f"/api/v1/quotations/{new.id}/send", headers=env["h"]).status_code == 200
    latest = tool(client, "send-quotation", env["tid"], lead_id=lead["lead_id"]).json()
    assert (latest["folio"], latest["event_status"]) == (new.quote_number, None)
