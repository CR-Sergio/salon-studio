"""Issue 136: «Eventos» empieza por hoy y lo próximo, y las listas de eventos y cotizaciones no consultan fila por fila."""
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import event as sa_event

from app.clock import DEFAULT_TIMEZONE, now_utc, today_in
from app.db import engine
from app.models import (Coupon, DateHold, Event, EventStatus, Lead, LeadStage, Location, Quotation, QuotationStatus, UserRole)

TODAY = today_in(DEFAULT_TIMEZONE)


def _quote(db, tid, days, status, **extra):
    n = db.query(Quotation).count() + 1
    lead = Lead(tenant_id=tid, first_name=f"L{n}", phone=f"+5281{n:08d}", stage=LeadStage.WON)
    loc = Location(tenant_id=tid, name=f"Salón {n}")
    db.add_all([lead, loc])
    db.flush()
    q = Quotation(tenant_id=tid, lead_id=lead.id, quote_number=f"COT-{n:04d}", status=status, total=Decimal(1000),
                  event_date=TODAY + timedelta(days=days), location_id=loc.id, valid_until=TODAY + timedelta(days=30), **extra)
    db.add(q)
    db.flush()
    return q


def _event(db, tid, days, status=EventStatus.CONFIRMED):
    q = _quote(db, tid, days, QuotationStatus.ACCEPTED)
    db.add(Event(tenant_id=tid, quotation_id=q.id, title=q.quote_number, event_date=q.event_date, location_id=q.location_id,
                 status=status, **({"closed_at": now_utc(), "survey_due_at": now_utc(), "closure_json": {}} if status == EventStatus.CLOSED else {})))
    db.flush()


def _queries(client, headers, url):
    count = []

    def hook(*_):
        count.append(1)

    sa_event.listen(engine, "before_cursor_execute", hook)
    try:
        r = client.get(url, headers=headers)
    finally:
        sa_event.remove(engine, "before_cursor_execute", hook)
    assert r.status_code == 200, r.text
    return len(count), r.json()


def test_primero_hoy_y_lo_proximo_y_despues_lo_pasado_del_mas_reciente_al_mas_viejo(client, db, make_user):
    user, h = make_user(UserRole.ADMIN)
    for days in (-30, 20, -1, 0, 5):
        _event(db, user.tenant_id, days, EventStatus.CLOSED if days < 0 else EventStatus.CONFIRMED)
    db.commit()
    seen = [e["event_date"] for e in client.get("/api/v1/events", headers=h).json()]
    assert seen == [(TODAY + timedelta(days=d)).isoformat() for d in (0, 5, 20, -1, -30)]


def test_la_lista_de_eventos_no_consulta_mas_con_mas_eventos(client, db, make_user):
    user, h = make_user(UserRole.ADMIN)
    _event(db, user.tenant_id, 1)
    db.commit()
    few, _ = _queries(client, h, "/api/v1/events")
    for days in range(2, 12):
        _event(db, user.tenant_id, days)
    db.commit()
    many, body = _queries(client, h, "/api/v1/events")
    assert (len(body), many) == (11, few)


def _batch(db, tid, start):
    """Una enviada libre, una con la fecha apartada por otro, una con evento de otro, una aceptada con su evento y un borrador con cupón."""
    _quote(db, tid, start, QuotationStatus.SENT)
    held, sold = _quote(db, tid, start + 1, QuotationStatus.SENT), _quote(db, tid, start + 2, QuotationStatus.SENT)
    other = _quote(db, tid, start + 3, QuotationStatus.REJECTED)
    db.add(DateHold(tenant_id=tid, location_id=held.location_id, lead_id=other.lead_id, hold_date=held.event_date,
                    expires_at=now_utc() + timedelta(hours=48)))
    winner = _quote(db, tid, start + 2, QuotationStatus.ACCEPTED)
    winner.location_id = sold.location_id
    db.add(Event(tenant_id=tid, quotation_id=winner.id, title="Ganó", event_date=sold.event_date, location_id=sold.location_id))
    coupon = Coupon(tenant_id=tid, code=f"C{start}", discount_percentage=Decimal(10))
    db.add(coupon)
    db.flush()
    _quote(db, tid, start + 4, QuotationStatus.DRAFT, coupon_id=coupon.id)
    db.flush()
    return {held.quote_number, sold.quote_number}


def test_la_lista_de_cotizaciones_no_consulta_mas_con_mas_cotizaciones(client, db, make_user):
    user, h = make_user(UserRole.ADMIN)
    taken = _batch(db, user.tenant_id, 10)
    db.commit()
    client.get("/api/v1/quotations", headers=h)  # las reglas del salón se crean en la primera lectura
    few, _ = _queries(client, h, "/api/v1/quotations")
    for start in (20, 30, 40):
        taken |= _batch(db, user.tenant_id, start)
    db.commit()
    many, body = _queries(client, h, "/api/v1/quotations")
    assert {q["quote_number"] for q in body if q["date_held_by_other"]} == taken
    assert many == few
