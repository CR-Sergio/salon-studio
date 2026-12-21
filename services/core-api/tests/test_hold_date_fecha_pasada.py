"""Fix #41 · DEC #9 (Operativo §2.3): no se aparta una fecha pasada ni se suelta por ella el apartado futuro del lead."""
from datetime import timedelta

from sqlalchemy import select

from app.clock import DEFAULT_TIMEZONE, today_in
from app.models import DateHold, HoldStatus
from tests.test_leads import NEW_LEAD
from tests.test_quotations import Q, setup  # noqa: F401  (fixture)


def test_apartar_una_fecha_pasada_se_rechaza_y_conserva_el_apartado_futuro(client, setup, db):
    h = setup["h"]
    lead = client.post("/api/v1/crm/leads", json={**NEW_LEAD, "phone": "5215510000411", "guest_count": 50,
                                                  "tentative_date": "2025-04-19", "preferred_location_id": setup["loc"]["id"]}, headers=h).json()
    futura = today_in(DEFAULT_TIMEZONE) + timedelta(days=60)
    q1 = client.post(Q, json={"lead_id": lead["id"]}, headers=h).json()["id"]
    assert client.patch(f"{Q}/{q1}", json={"event_date": futura.isoformat()}, headers=h).status_code == 200
    assert client.post(f"{Q}/{q1}/hold", headers=h).status_code == 200

    q2 = client.post(Q, json={"lead_id": lead["id"]}, headers=h).json()["id"]
    r = client.post(f"{Q}/{q2}/hold", headers=h)
    assert r.status_code == 422, r.text
    assert r.json()["detail"] == "La fecha del evento ya pasó"
    holds = db.scalars(select(DateHold).where(DateHold.lead_id == lead["id"])).all()
    assert [(x.hold_date, x.status) for x in holds] == [(futura, HoldStatus.ACTIVE)]
