"""A04 · una cita CONFIRMADA sigue en el calendario (DEC Sprint 2: SCHEDULED/CONFIRMED/DONE/CANCELLED)."""
from datetime import datetime, timezone

import pytest

from app.models import Appointment, AppointmentStatus, EventType, Lead, Location, UserRole


@pytest.mark.parametrize("estado,visible", [(AppointmentStatus.SCHEDULED, True), (AppointmentStatus.CONFIRMED, True),
                                            (AppointmentStatus.DONE, False), (AppointmentStatus.CANCELLED, False)])
def test_calendario_muestra_citas_vigentes(client, make_user, db, estado, visible):
    user, headers = make_user(role=UserRole.SALES)
    loc = Location(name="Salón", tenant_id=user.tenant_id)
    lead = Lead(tenant_id=user.tenant_id, first_name="Ana", phone="+528182491121", event_type=EventType.BODA)
    db.add_all([loc, lead])
    db.flush()
    db.add(Appointment(tenant_id=user.tenant_id, lead_id=lead.id, location_id=loc.id, title="Visita", status=estado,
                       scheduled_at=datetime(2027, 1, 15, 18, 0, tzinfo=timezone.utc)))
    db.commit()
    cal = client.get("/api/v1/calendar?month=2027-01", headers=headers).json()
    kinds = [e["kind"] for e in cal["locations"][0]["entries"]]
    assert ("APPOINTMENT" in kinds) is visible
