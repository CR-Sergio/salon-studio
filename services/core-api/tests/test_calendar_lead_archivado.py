"""A04 · al archivar un lead sus citas y apartados dejan de ocupar el calendario (DEC: borrar = archivar)."""
from datetime import date, datetime, timedelta, timezone

from app import clock
from app.models import Appointment, AppointmentStatus, DateHold, EventType, HoldStatus, Lead, Location, UserRole


def test_calendario_oculta_citas_y_apartados_de_leads_archivados(client, make_user, db):
    user, headers = make_user(role=UserRole.ADMIN)
    loc = Location(name="Salón", tenant_id=user.tenant_id)
    lead = Lead(tenant_id=user.tenant_id, first_name="Ana", phone="+528182491121", event_type=EventType.BODA)
    db.add_all([loc, lead])
    db.flush()
    db.add(Appointment(tenant_id=user.tenant_id, lead_id=lead.id, location_id=loc.id, title="Visita",
                       status=AppointmentStatus.SCHEDULED, scheduled_at=datetime(2027, 1, 15, 18, 0, tzinfo=timezone.utc)))
    db.add(DateHold(tenant_id=user.tenant_id, lead_id=lead.id, location_id=loc.id, hold_date=date(2027, 1, 20),
                    status=HoldStatus.ACTIVE, expires_at=clock.now_utc() + timedelta(hours=48)))
    db.commit()
    antes = client.get("/api/v1/calendar?month=2027-01", headers=headers).json()
    assert {e["kind"] for e in antes["locations"][0]["entries"]} == {"APPOINTMENT", "HOLD"}

    assert client.delete(f"/api/v1/crm/leads/{lead.id}", headers=headers).status_code == 204

    despues = client.get("/api/v1/calendar?month=2027-01", headers=headers).json()
    assert despues["locations"][0]["entries"] == []
