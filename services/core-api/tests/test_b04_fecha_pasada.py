"""B04 y A06 · una propuesta cuya fecha ya pasó no se acepta (issue #53; DEC #9, Operativo §2.3)."""
from datetime import timedelta

from sqlalchemy import select

from app import proposals
from app.clock import DEFAULT_TIMEZONE, today_in
from app.models import LeadActivity, Quotation
from tests.test_commercial_flow import Q, env  # noqa: F401

PASADA = "La fecha del evento ya pasó"


def _con_fecha_pasada(db, env):  # noqa: F811
    lead, q = env["quotation"]("Camila")
    row = db.get(Quotation, q["id"])
    row.event_date = today_in(DEFAULT_TIMEZONE) - timedelta(days=1)
    db.commit()
    return lead, row


def test_b04_no_ofrece_ni_acepta_una_propuesta_con_fecha_pasada(client, db, env):  # noqa: F811
    lead, q = _con_fecha_pasada(db, env)
    link = f"/api/v1/public/proposals/{proposals.sign(q.id)}"
    assert client.get(link).json()["date_passed"] is True
    r = client.post(f"{link}/accept", json={"accept_terms": True})
    assert (r.status_code, r.json()["detail"]) == (422, PASADA)
    db.refresh(q)
    assert q.status.value == "SENT" and q.accepted_at is None
    assert not db.scalars(select(LeadActivity).where(LeadActivity.lead_id == lead["id"], LeadActivity.description.ilike("%aceptó%"))).all()


def test_a06_tampoco_registra_la_aceptacion(client, db, env):  # noqa: F811
    _, q = _con_fecha_pasada(db, env)
    r = client.post(f"{Q}/{q.id}/accept", headers=env["h"])
    assert (r.status_code, r.json()["detail"]) == (422, PASADA)
    db.refresh(q)
    assert q.status.value == "SENT"


def test_una_propuesta_vigente_no_sale_como_pasada(client, env):  # noqa: F811
    _, q = env["quotation"]("Camila")
    assert client.get(f"/api/v1/public/proposals/{proposals.sign(q['id'])}").json()["date_passed"] is False
