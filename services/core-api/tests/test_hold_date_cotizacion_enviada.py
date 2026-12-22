"""Fix #7 · C01b: el apartado de 48 h cae en la fecha y el recinto pedidos aunque el lead ya tenga una cotización SENT."""
import uuid
from datetime import date, timedelta

from sqlalchemy import select

from app.models import DateHold, HoldStatus
from tests.test_sprint10 import DAY, _sent_quotation, env, tool  # noqa: F401  (fixture)


def test_apartado_con_cotizacion_enviada_respeta_fecha_y_recinto_pedidos(client, env, db):  # Operativo §2.1
    lead, sent = _sent_quotation(client, env)
    other = client.post("/api/v1/locations", json={"name": "Jardín", "banquet_capacity": 300}, headers=env["h"]).json()
    new_day = date.fromisoformat(DAY) + timedelta(days=7)
    held = tool(client, "hold-date", env["tid"], lead_id=lead["lead_id"], date=new_day.isoformat(), location_id=other["id"])
    assert held.status_code == 200, held.text
    holds = db.scalars(select(DateHold).where(DateHold.lead_id == uuid.UUID(lead["lead_id"]),
                                              DateHold.status == HoldStatus.ACTIVE)).all()
    assert {(h.location_id, h.hold_date) for h in holds} >= {(uuid.UUID(other["id"]), new_day)}
    assert held.json()["expires_at"] is not None
