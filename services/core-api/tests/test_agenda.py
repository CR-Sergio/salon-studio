"""DEC: EVENTS con recinto (sin dos eventos por recinto y fecha) y apartado tentativo de 48 h (Operativo §2.1, §2.3)."""
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from app.db import engine
from app.models import DateHold, Event, HoldStatus, Lead, Location, Quotation, Tenant

DAY = date(2027, 3, 20)


@pytest.fixture
def ctx(db):
    t = Tenant(name="T")
    db.add(t)
    db.flush()
    salon, jardin = Location(name="Salón", tenant_id=t.id), Location(name="Jardín", tenant_id=t.id)
    lead = Lead(tenant_id=t.id, first_name="L", phone="+528182491120")
    db.add_all([salon, jardin, lead])
    db.flush()
    q = Quotation(lead_id=lead.id, quote_number="COT-1", tenant_id=t.id)
    db.add(q)
    db.commit()
    return t, salon, jardin, lead, q


def test_events_conserva_el_srs_y_agrega_recinto_y_tenant():
    cols = {c["name"] for c in inspect(engine).get_columns("events")}
    assert {"id", "quotation_id", "title", "event_type", "event_date", "max_capacity"} <= cols  # SRS §4
    assert {"location_id", "tenant_id"} <= cols  # DEC


def test_no_hay_dos_eventos_en_el_mismo_recinto_y_fecha(db, ctx):
    t, salon, jardin, _, q = ctx
    ev = lambda loc, d=DAY: Event(quotation_id=q.id, title="E", event_date=d, location_id=loc.id, tenant_id=t.id)
    db.add_all([ev(salon), ev(jardin), ev(salon, DAY + timedelta(days=1))])  # otro recinto u otro día: sí
    db.commit()
    db.add(ev(salon))
    with pytest.raises(IntegrityError):
        db.commit()


def test_un_solo_apartado_vigente_por_recinto_y_fecha(db, ctx):
    t, salon, jardin, lead, _ = ctx
    exp = datetime.now(timezone.utc) + timedelta(hours=48)
    hold = lambda loc, status=HoldStatus.ACTIVE: DateHold(tenant_id=t.id, location_id=loc.id, lead_id=lead.id, hold_date=DAY, expires_at=exp, status=status)
    db.add_all([hold(salon), hold(jardin), hold(salon, HoldStatus.EXPIRED), hold(salon, HoldStatus.RELEASED)])
    db.commit()
    db.add(hold(salon))
    with pytest.raises(IntegrityError):
        db.commit()


def test_un_recinto_con_eventos_no_se_puede_borrar(db, ctx):
    t, salon, _, _, q = ctx
    db.add(Event(quotation_id=q.id, title="E", event_date=DAY, location_id=salon.id, tenant_id=t.id))
    db.commit()
    db.delete(salon)
    with pytest.raises(IntegrityError):
        db.commit()
