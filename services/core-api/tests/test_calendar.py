"""A04 · Calendario por recinto (PLAN_FASE3 §8, Sprint 9): eventos, apartados vigentes, citas y liberar fecha."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from app.models import (Appointment, DateHold, Event, EventType, HoldStatus, Lead, Location, Payment, PaymentKind, Quotation,
                        UserRole)


def _setup(db, tenant_id, user_id):
    salon, jardin = Location(name="Salón Gran Imperial", tenant_id=tenant_id, banquet_capacity=500), Location(name="Jardín", tenant_id=tenant_id)
    lead = Lead(tenant_id=tenant_id, first_name="Sofía", last_name="Valenzuela", phone="+528182491120", event_type=EventType.BODA,
                assigned_user_id=user_id)
    db.add_all([salon, jardin, lead])
    db.flush()
    q_event = Quotation(lead_id=lead.id, quote_number="COT-1", tenant_id=tenant_id, location_id=jardin.id, event_date=date(2027, 3, 6),
                        total=Decimal("100000"))
    q_hold = Quotation(lead_id=lead.id, quote_number="COT-2", tenant_id=tenant_id, location_id=salon.id, event_date=date(2027, 3, 20),
                       total=Decimal("525000"), guest_count=350)
    db.add_all([q_event, q_hold])
    db.flush()
    db.add(Event(quotation_id=q_event.id, title="Gala Ríos", event_date=date(2027, 3, 6), location_id=jardin.id, tenant_id=tenant_id, max_capacity=420))
    db.add(Payment(tenant_id=tenant_id, quotation_id=q_event.id, kind=PaymentKind.DEPOSIT, amount=Decimal("30000"), paid_at=date(2026, 11, 1)))
    hold = DateHold(tenant_id=tenant_id, location_id=salon.id, lead_id=lead.id, hold_date=date(2027, 3, 20),
                    expires_at=datetime.now(timezone.utc) + timedelta(hours=28))
    vencido = DateHold(tenant_id=tenant_id, location_id=salon.id, lead_id=lead.id, hold_date=date(2027, 3, 21),
                       expires_at=datetime.now(timezone.utc) - timedelta(hours=1))
    db.add_all([hold, vencido, Appointment(tenant_id=tenant_id, lead_id=lead.id, location_id=salon.id, title="Visita al salón",
                                           scheduled_at=datetime(2027, 3, 10, 17, 0, tzinfo=timezone.utc))])
    db.commit()
    return salon, jardin, hold


def test_calendario_del_mes_por_recinto(client, make_user, db):
    user, headers = make_user(role=UserRole.SALES)
    salon, jardin, hold = _setup(db, user.tenant_id, user.id)
    cal = client.get("/api/v1/calendar?month=2027-03", headers=headers).json()
    by_name = {loc["name"]: loc for loc in cal["locations"]}
    jardin_entries = by_name["Jardín"]["entries"]
    assert jardin_entries[0]["kind"] == "EVENT" and jardin_entries[0]["paid"] == "30000.00" and jardin_entries[0]["guests"] == 420
    kinds = {(e["kind"], e["date"]) for e in by_name["Salón Gran Imperial"]["entries"]}
    assert ("HOLD", "2027-03-20") in kinds and ("HOLD", "2027-03-21") not in kinds  # el vencido no aparece
    assert ("APPOINTMENT", "2027-03-10") in kinds
    h = next(e for e in by_name["Salón Gran Imperial"]["entries"] if e["kind"] == "HOLD")
    assert h["deposit_required"] == "157500.00" and h["lead_name"] == "Sofía Valenzuela" and h["executive"] == "Usuario Prueba"
    assert client.get("/api/v1/calendar?month=2027-13", headers=headers).status_code == 422


def test_calendario_no_muestra_otro_tenant(client, make_user, db):
    user, _ = make_user()
    _setup(db, user.tenant_id, user.id)
    _, ajeno = make_user()
    assert client.get("/api/v1/calendar?month=2027-03", headers=ajeno).json()["locations"] == []


def test_liberar_fecha(client, make_user, db):
    user, headers = make_user()
    _, _, hold = _setup(db, user.tenant_id, user.id)
    assert client.post(f"/api/v1/holds/{hold.id}/release", headers=headers).status_code == 200
    db.refresh(hold)
    assert hold.status == HoldStatus.RELEASED
    assert client.post(f"/api/v1/holds/{hold.id}/release", headers=headers).status_code == 409
    _, ajeno = make_user()
    assert client.post(f"/api/v1/holds/{hold.id}/release", headers=ajeno).status_code == 404
