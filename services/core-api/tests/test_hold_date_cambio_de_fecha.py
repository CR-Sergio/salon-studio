"""Fix #19 · DEC DATE_HOLDS: al apartar otra fecha, el apartado anterior del lead se libera."""
import uuid
from datetime import date, timedelta

from sqlalchemy import select

from app.models import DateHold, HoldStatus
from tests.test_sprint10 import DAY, _c01, env, tool  # noqa: F401  (fixture)


def test_apartar_otra_fecha_libera_el_apartado_anterior(client, env, db):  # Operativo §2.3
    lead = _c01(client, env)
    new_day = date.fromisoformat(DAY) + timedelta(days=7)
    for day in (DAY, new_day.isoformat()):
        r = tool(client, "hold-date", env["tid"], lead_id=lead["lead_id"], date=day, location_id=env["loc"]["id"])
        assert r.status_code == 200, r.text
    holds = db.scalars(select(DateHold).where(DateHold.lead_id == uuid.UUID(lead["lead_id"]))).all()
    assert {(h.hold_date, h.status) for h in holds} == {(date.fromisoformat(DAY), HoldStatus.RELEASED),
                                                         (new_day, HoldStatus.ACTIVE)}
