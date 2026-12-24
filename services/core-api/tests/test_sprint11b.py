"""Sprint 11b (SPRINT11B_DISENO): cierre A10, cancelación P-42, encuesta C05 y borrado P-45. Las reglas B0-B10 son las de §6.2."""
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from decimal import Decimal
from threading import Barrier
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import func, select

from app import clock, event_lifecycle as lifecycle, guest_flow, outgoing, survey_flow
from app.models import (CancelNotice, ChargeUnit, DateHold, DecorationCatalog, Event, EventStatus, EventType, Guest, HoldStatus, Invitation, Lead, LeadActivity, LeadStage,
                        Location, Payment, PaymentKind, Quotation, RsvpStatus, SurveyResponse, Tenant, UsageEvent, UserRole, WaChannel, WaContact)
from app.routers import closure as closure_router
from tests.test_sprint11 import LOPEZ, MATEO, TODAY, env, internal, make_event, send_all, setup_guests, tap  # noqa: F401 · env es un fixture

ZONE = ZoneInfo(clock.DEFAULT_TIMEZONE)
HOST = "+528110000000"
BREAKDOWN = {"tolerance": {"percentage": "5", "guests": 11, "extra_guest_price": "1150.00"}, "tax": {"percentage": "16"},
             "payments": [{"kind": "DEPOSIT", "amount": "30000.00", "due_date": None}, {"kind": "SECOND", "amount": "40000.00", "due_date": None},
                          {"kind": "FINAL", "amount": "30000.00", "due_date": None}]}


def at(day: date, hour: int = 12, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=ZONE)


@pytest.fixture
def freeze(monkeypatch):
    return lambda moment: monkeypatch.setattr(clock, "now_utc", lambda: moment)


@pytest.fixture
def life(env, db, monkeypatch):  # noqa: F811
    """El evento de `env` con cotización de 100,000 y 70,000 pagados, y el broker del cierre como lista de trabajos."""
    q = db.get(Quotation, env["ev"].quotation_id)
    env["ev"].event_type = EventType.BODA
    q.total, q.breakdown_json, q.location_id, q.event_date = Decimal("100000"), BREAKDOWN, env["ev"].location_id, env["ev"].event_date
    db.add_all(Payment(tenant_id=env["tid"], quotation_id=q.id, kind=k, amount=a, paid_at=TODAY)
               for k, a in ((PaymentKind.DEPOSIT, Decimal("30000")), (PaymentKind.SECOND, Decimal("40000"))))
    db.commit()
    jobs = []

    def broker(path, payload, timeout=30):
        jobs.append(payload)
        return httpx.Response(202, json={"ok": True, "host_error": None}, request=httpx.Request("POST", "http://broker" + path))

    monkeypatch.setattr(closure_router, "_signed_post", broker)
    return {**env, "q": str(q.id), "lead_id": q.lead_id, "cancel_jobs": jobs, "day": env["ev"].event_date}


def notices(client):
    return internal(client, "cancel-notices/due").json()["items"]


def authorize_notice(client, life, notice_id, **over):
    return internal(client, "authorize-send", **{"tenant_id": str(life["tid"]), "kind": "GUESTS",
                                                 "guest": {"notice_id": notice_id, "purpose": "CANCEL_NOTICE"}, **over})


def send_failed(client, tenant_id, **guest):
    return internal(client, "send-failed", tenant_id=str(tenant_id), kind="GUESTS", **({"guest": guest} if guest else {}))


def guest_notices(client, life):
    return client.get(url(life, "cancellation"), headers=life["h"]).json()["guest_notices"]


def url(life, path):
    return f"/api/v1/events/{life['eid']}/{path}"


def cancel(client, life, **body):
    return client.post(url(life, "cancel"), json={"reason": "Cambio de planes", **body}, headers=life["h"])


def close(client, life, attendance=220, extras=()):
    return client.post(url(life, "close"), json={"attendance": attendance, "extras": list(extras)}, headers=life["h"])


def fresh(db, model, key):
    db.expire_all()
    return db.get(model, key if isinstance(key, uuid.UUID) else uuid.UUID(key))


def confirm(client, life, db, phone):
    inv = send_all(client, life, db)[phone]
    assert internal(client, "authorize-send", tenant_id=str(life["tid"]), kind="GUESTS",
                    guest={"invitation_id": str(inv.id), "purpose": "INVITATION"}).status_code == 200
    assert tap(client, life, phone, f"rsvp:plato:{inv.id}:RES").json()["kind"] == "PASS"
    return inv


def authorize_survey(client, life, survey_id, purpose="SURVEY"):
    return internal(client, "authorize-send", tenant_id=str(life["tid"]), kind="GUESTS", guest={"survey_id": survey_id, "purpose": purpose})


# ---------- funciones puras ----------
@pytest.mark.parametrize("closed_at,event_day,expected", [
    (at(date(2027, 3, 20), 23), date(2027, 3, 20), at(date(2027, 3, 21), 10)),
    (at(date(2027, 3, 21), 4), date(2027, 3, 20), at(date(2027, 3, 21), 10)),  # terminó a las 03:00: la 10:00 de ese día ya es "el siguiente"
    (at(date(2027, 3, 20), 9), date(2027, 3, 20), at(date(2027, 3, 21), 10)),  # se cierra temprano: nunca el mismo día del evento
    (at(date(2027, 3, 21), 10), date(2027, 3, 20), at(date(2027, 3, 22), 10)),
    (at(date(2027, 7, 1), 18), date(2027, 3, 20), at(date(2027, 7, 2), 10)),  # se cerró tarde
])
def test_q29_la_encuesta_sale_a_las_10_del_dia_siguiente(closed_at, event_day, expected):
    assert lifecycle.survey_due_at(closed_at, event_day, ZONE) == expected


def test_q32_cierre_del_mockup_a10():
    """275 asistentes contra un umbral de 273 (260 + 5 %) son 2 personas a $1,150."""
    t = lifecycle.Terms(260, 13, Decimal("1150"), Decimal("16"))
    c = lifecycle.closure(t, 275, [lifecycle.ClosureLine("x", "Hora extra", "POR_HORA", Decimal("1.5"), Decimal("8000"))], 250)
    assert (c.excess_guests, c.subtotal, c.tax, c.total) == (2, Decimal("14300.00"), Decimal("2288.00"), Decimal("16588.00"))
    assert lifecycle.closure(t, 273, [], 0).total == 0 and lifecycle.closure(lifecycle.terms(None, None), 900, [], 0).excess_guests == 0


def test_b1_b2_tabla_de_mensajes_por_estado():
    allowed = {s: {p for p in ("INVITATION", "DISHES", "PASS", "ANSWER", "CANCEL_NOTICE", "SURVEY") if guest_flow.allows(s, p)} for s in EventStatus}
    assert allowed == {EventStatus.CONFIRMED: {"INVITATION", "DISHES", "PASS", "ANSWER"}, EventStatus.CLOSED: {"SURVEY", "ANSWER"},
                       EventStatus.CANCELLED: {"CANCEL_NOTICE", "ANSWER"}}


def test_c05_forma_b_tres_toques_y_cambio_de_calificacion():
    sid = uuid.uuid4()
    row, seen = survey_flow.SurveyRow(), []
    for value in ("salon:5", "banquet:4", "service:bajo", "service:2", "salon:3"):
        row, message = survey_flow.apply_tap(row, survey_flow.parse_tap(f"enc:{sid}:{value}"))
        seen.append((message["text"], [b["title"] for b in message.get("buttons", [])]))
    assert row == survey_flow.SurveyRow(3, 4, 2) and row.pending is None
    scores = ["5 · Excelente", "4 · Muy bien", "1 a 3"]
    assert seen == [("¿Y el *banquete*?", scores), ("¿Y la *atención* del personal?", scores),
                    ("¿Cuál le das?", ["3 · Regular", "2 · Malo", "1 · Muy malo"]), (survey_flow.COMMENT_TEXT, []), ("Anotado.", [])]
    first = survey_flow.parse_tap(f"enc:{sid}:salon:5")
    once, asked = survey_flow.apply_tap(survey_flow.SurveyRow(), first)
    assert survey_flow.apply_tap(once, first) == (once, asked)  # un reintento del broker repite la pregunta que sigue
    assert all(len(title) <= 20 for _, titles in seen for title in titles)
    for bad in ("enc:x:salon:5", f"enc:{sid}:salon:6", f"enc:{sid}:precio:5", "rsvp:si:1", ""):
        with pytest.raises(ValueError):
            survey_flow.parse_tap(bad)


# ---------- cancelar (P-42) ----------
@pytest.mark.parametrize("days,percentage,refund", [(100, "80", "56000.00"), (60, "50", "35000.00"), (10, "0", "0.00")])
def test_cancelar_reembolsa_80_50_0_libera_la_fecha_y_avisa(client, life, db, freeze, days, percentage, refund):
    freeze(at(life["day"] - timedelta(days=days)))
    quote = client.get(url(life, "cancellation"), headers=life["h"]).json()
    assert (quote["days_before"], Decimal(quote["refund_percentage"]), quote["refund_amount"]) == (days, Decimal(percentage), refund)
    r = cancel(client, life)
    assert r.status_code == 200 and r.json()["refund_amount"] == refund and r.json()["replayed"] is False
    ev = fresh(db, Event, life["eid"])
    assert (ev.status, ev.paid_total_at_cancel, ev.refund_amount) == (EventStatus.CANCELLED, Decimal("70000.00"), Decimal(refund))
    lead = db.get(Lead, life["lead_id"])
    assert lead.stage == LeadStage.WON
    assert "Canceló el evento" in db.scalar(select(LeadActivity.description).where(LeadActivity.lead_id == lead.id))
    [job] = life["cancel_jobs"]
    assert job["action"] == "SEND_CANCEL_NOTICE" and job["host"]["phone"] == HOST and notices(client) == []
    assert ("35,000.00 MXN, el 50 %" in job["host"]["vars"]["detail"]) == (days == 60)
    make_event(db, life["tid"], life["loc"]["id"], days=(life["day"] - TODAY).days, title="Otro cliente")  # la fecha quedó libre


def test_b3_los_dias_se_cuentan_en_la_zona_del_salon(client, life, freeze):
    """A las 20:00 del salón ya es mañana en UTC: a 30 días sigue siendo 50 %."""
    freeze(at(life["day"] - timedelta(days=30), 20))
    assert Decimal(client.get(url(life, "cancellation"), headers=life["h"]).json()["refund_percentage"]) == 50


def test_b4_solo_se_cancela_antes_de_la_fecha(client, life, freeze):
    freeze(at(life["day"], 0, 30))
    r = cancel(client, life)
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "EVENT_DATE_PASSED")


def test_cancelar_es_solo_de_admin_y_pide_motivo(client, life, db, make_user):
    _, sales = make_user(role=UserRole.SALES, tenant=db.get(Tenant, life["tid"]))
    for headers in (sales, life["host_h"]):
        assert client.post(url(life, "cancel"), json={"reason": "x"}, headers=headers).status_code == 403
    _, foreign = make_user(role=UserRole.ADMIN)
    assert client.post(url(life, "cancel"), json={"reason": "x"}, headers=foreign).status_code == 404
    assert client.post(url(life, "close"), json={"attendance": 1}, headers=foreign).status_code == 404
    assert cancel(client, life, reason="   ").status_code == 422
    assert client.get(url(life, "closure"), headers=life["host_h"]).status_code == 403


def test_b6_cancelar_dos_veces_a_la_vez_da_un_solo_aviso(client, life, monkeypatch):
    barrier, locked = Barrier(2), closure_router._locked

    def together(*args):
        barrier.wait(10)  # las dos peticiones llegan juntas al candado
        return locked(*args)

    monkeypatch.setattr(closure_router, "_locked", together)
    with ThreadPoolExecutor(2) as pool:
        replies = [f.result().json() for f in [pool.submit(cancel, client, life) for _ in range(2)]]
    assert sorted(r["replayed"] for r in replies) == [False, True] and len(life["cancel_jobs"]) == 1
    assert replies[0]["refund_amount"] == replies[1]["refund_amount"]


def test_aviso_a_invitados_solo_con_invitacion_enviada(client, life, db, make_user):
    setup_guests(client, life)
    confirm(client, life, db, LOPEZ)  # solo López tiene sent_at; a Mateo no le salió
    assert cancel(client, life, notify_guests=True).json()["guest_notices"] == {
        "enabled": True, "recipients": 1, "sent": 0, "without_quota": 0, "failed": 0}
    [item] = notices(client)
    assert item["phone"] == LOPEZ and item["vars"] == {
        "name": "Familia López", "event": "la boda de Camila y Andrés", "event_date": life["day"].isoformat(), "location": "Salón Gran Imperial",
        "detail": "Si tienes dudas, escribe al salón."}
    assert authorize_notice(client, life, item["notice_id"], tenant_id=str(make_user(role=UserRole.ADMIN)[0].tenant_id)).status_code == 404
    assert authorize_notice(client, life, item["notice_id"], guest={"notice_id": item["notice_id"], "purpose": "PASS"}).status_code == 404
    assert [authorize_notice(client, life, item["notice_id"]).status_code for _ in range(2)] == [200, 403]
    assert notices(client) == [] and guest_notices(client, life)["sent"] == 1


def test_sin_pedirlo_no_se_avisa_a_los_invitados(client, life, db):
    setup_guests(client, life)
    confirm(client, life, db, LOPEZ)
    assert cancel(client, life, notify_guests=False).json()["guest_notices"] is None and notices(client) == []


def test_un_pase_o_una_invitacion_que_whatsapp_rechaza_no_queda_como_enviado(client, life, db):
    setup_guests(client, life)
    inv = confirm(client, life, db, LOPEZ)
    used = lambda: db.scalar(select(func.sum(UsageEvent.quantity)).where(UsageEvent.tenant_id == life["tid"]))  # noqa: E731
    before, guest = used(), {"invitation_id": str(inv.id), "purpose": "PASS", "qr_code_hash": fresh(db, Invitation, inv.id).qr_code_hash}
    assert internal(client, "authorize-send", tenant_id=str(life["tid"]), kind="GUESTS", guest=guest).status_code == 200
    summary = lambda: client.get(url(life, "rsvp-summary"), headers=life["h"]).json()["without_pass"]  # noqa: E731
    assert summary() == [] and used() == before + 1
    db.commit()
    assert send_failed(client, life["tid"], **guest).status_code == 200
    assert len(summary()) == 1 and used() == before
    send_failed(client, life["tid"], invitation_id=str(inv.id), purpose="INVITATION")
    assert fresh(db, Invitation, inv.id).sent_at is None


def test_un_aviso_que_no_salio_se_reintenta_y_a10_dice_cuantos_faltan(client, life, db, freeze):
    """#71: el broker caído, sin cupo o con el módulo apagado no pierde avisos en silencio."""
    now = at(life["day"] - timedelta(days=60))
    setup_guests(client, life)
    confirm(client, life, db, LOPEZ)
    freeze(now)
    cancel(client, life, notify_guests=True)
    [item] = notices(client)
    tenant = db.get(Tenant, life["tid"])
    before, tenant.modules = tenant.modules, []
    db.commit()
    assert notices(client) == [] and guest_notices(client, life)["enabled"] is False
    fresh(db, Tenant, life["tid"]).modules = before
    db.commit()
    authorize_notice(client, life, item["notice_id"])
    assert send_failed(client, life["tid"], notice_id=item["notice_id"], purpose="CANCEL_NOTICE").status_code == 200
    assert notices(client) == []
    freeze(now + timedelta(minutes=outgoing.RETRY_MINUTES))
    assert [i["notice_id"] for i in notices(client)] == [item["notice_id"]]
    fresh(db, Tenant, life["tid"]).max_whatsapp_month = 0
    db.commit()
    assert authorize_notice(client, life, item["notice_id"]).status_code == 429
    assert notices(client) == [] and guest_notices(client, life)["without_quota"] == 1


def test_el_aviso_de_cancelacion_no_sale_despues_de_la_fecha(client, life, db, freeze):
    setup_guests(client, life)
    confirm(client, life, db, LOPEZ)
    cancel(client, life, notify_guests=True)
    freeze(at(life["day"], 23, 59))
    assert len(notices(client)) == 1
    freeze(at(life["day"] + timedelta(days=1), 0, 1))
    assert notices(client) == []


def test_si_el_aviso_no_sale_la_cancelacion_queda_y_se_dice(client, life, db, monkeypatch):
    monkeypatch.setattr(closure_router, "_signed_post", lambda *a, **k: httpx.Response(
        409, json={"detail": {"code": "NO_CHANNEL"}}, request=httpx.Request("POST", "http://broker")))
    assert cancel(client, life).json()["host_notice"] == "NO_CHANNEL"
    assert fresh(db, Event, life["eid"]).status == EventStatus.CANCELLED
    assert db.scalar(select(func.count()).select_from(LeadActivity).where(LeadActivity.description.contains("avísale por otro medio"))) == 1


def test_un_toque_viejo_de_un_evento_cancelado_o_cerrado_recibe_su_texto(client, life, db, freeze):
    setup_guests(client, life)
    inv = confirm(client, life, db, LOPEZ)
    cancel(client, life)
    out = tap(client, life, LOPEZ, f"rsvp:no:{inv.id}").json()
    assert out["reason"] == "EVENT_NOT_OPEN" and "cancelado" in out["messages"][0]["text"]
    guest = {"invitation_id": str(inv.id)}
    codes = {p: internal(client, "authorize-send", tenant_id=str(life["tid"]), kind="GUESTS", guest={**guest, "purpose": p}).status_code
             for p in ("ANSWER", "CANCEL_NOTICE", "PASS", "INVITATION", "SURVEY")}
    assert codes == {"ANSWER": 200, "CANCEL_NOTICE": 404, "PASS": 403, "INVITATION": 403, "SURVEY": 404}
    assert internal(client, "guests/context", tenant_id=str(life["tid"]), phone=LOPEZ).json()["guest"] is None


def test_el_invitado_de_un_evento_cancelado_se_reconoce_si_no_es_un_lead(client, life, db, make_user):
    setup_guests(client, life)
    inv = confirm(client, life, db, LOPEZ)
    ask = lambda phone=LOPEZ, tid=life["tid"]: internal(client, "guests/context", tenant_id=str(tid), phone=phone).json().get("cancelled")  # noqa: E731
    assert ask() is None  # sigue confirmado
    cancel(client, life)
    assert ask() == {"invitation_id": str(inv.id), "event": "la boda de Camila y Andrés"}
    assert ask("+528100000000") is None and ask(tid=make_user()[0].tenant_id) is None
    tenant = db.get(Tenant, life["tid"])
    before = list(tenant.modules)
    tenant.modules = [m for m in before if m != "WHATSAPP_INVITADOS"]
    db.commit()
    assert ask() is None  # sin el módulo no se le puede contestar
    tenant.modules = before
    other = make_user()[0].tenant_id
    db.add(Lead(tenant_id=other, first_name="En otro salón", phone=LOPEZ))
    db.commit()
    row = fresh(db, Invitation, inv.id)
    guest = fresh(db, Guest, row.guest_id)
    guest.rsvp_status, sent, row.sent_at = RsvpStatus.PENDING, row.sent_at, None
    db.commit()
    assert ask() is None  # la invitación nunca le llegó
    row.sent_at = sent
    db.commit()
    assert ask() is not None
    db.add(Lead(tenant_id=life["tid"], first_name="Familia López", phone=LOPEZ))
    db.commit()
    assert ask() is None  # ya es prospecto: lo atiende el bot de ventas


def test_b01_y_b03_de_un_evento_terminado_son_de_solo_lectura(client, life, db):
    guests = setup_guests(client, life)
    cancel(client, life)
    base, h = f"/api/v1/events/{life['eid']}", life["h"]
    calls = [client.patch(f"{base}/guests/{guests[0]['id']}", json={"group_name": "x"}, headers=h),
             client.post(f"{base}/guests/{guests[0]['id']}/rsvp", json={"action": "DECLINE"}, headers=h),
             client.post(f"{base}/guests/{guests[0]['id']}/pass", headers=h), client.post(f"{base}/invitations/send", headers=h),
             client.post(f"{base}/guests/import", files={"file": ("a.xlsx", b"x")}, headers=h),
             client.put(f"{base}/details", json={"host_names": "x", "menu_options": [{"code": "A", "name": "A", "button": "A"}]}, headers=h)]
    assert [(r.status_code, r.json()["detail"]["code"]) for r in calls] == [(409, "EVENT_NOT_OPEN")] * 6
    assert client.get(f"{base}/guests", headers=h).status_code == 200
    assert client.get(f"{base}/rsvp-summary", headers=h).json()["event"]["status"] == "CANCELLED"


# ---------- reembolsos ----------
def pay(client, life, kind, amount, **extra):
    return client.post(f"/api/v1/quotations/{life['q']}/payments", json={"kind": kind, "amount": amount, **extra}, headers=life["h"])


def test_el_reembolso_tiene_tope_y_no_cambia_lo_pagado(client, life, freeze, db):
    assert pay(client, life, "REFUND", "1").json()["detail"]["code"] == "EVENT_NOT_CANCELLED"
    freeze(at(life["day"] - timedelta(days=60)))
    cancel(client, life)
    assert pay(client, life, "FINAL", "100").json()["detail"]["code"] == "EVENT_CANCELLED"  # Q38
    first = pay(client, life, "REFUND", "20000").json()
    assert (first["paid_total"], first["refunded_total"], first["refund_amount"], first["event_status"]) == ("70000.00", "20000.00", "35000.00", "CANCELLED")
    exceeded = pay(client, life, "REFUND", "15000.01").json()["detail"]
    assert exceeded == {"code": "REFUND_EXCEEDED", "message": "El reembolso excede lo que falta por devolver ($15,000.00 MXN)"}
    assert pay(client, life, "REFUND", "1", paid_at=(life["day"] - timedelta(days=61)).isoformat()).status_code == 422  # antes de cancelar
    with ThreadPoolExecutor(2) as pool:
        codes = sorted(f.result().status_code for f in [pool.submit(pay, client, life, "REFUND", "15000") for _ in range(2)])
    assert codes == [201, 422]
    assert db.scalar(select(func.count()).select_from(Event).where(Event.quotation_id == uuid.UUID(life["q"]))) == 1


def test_a01_y_a04_no_cuentan_el_cancelado(client, life, db, freeze):
    month = life["day"].strftime("%Y-%m")
    entry = lambda: next(e for loc in client.get(f"/api/v1/calendar?month={month}", headers=life["h"]).json()["locations"]  # noqa: E731
                         for e in loc["entries"] if e["kind"] == "EVENT")
    board = lambda: client.get(f"/api/v1/dashboard/summary?month={month}", headers=life["h"]).json()  # noqa: E731
    assert entry()["status"] == "CONFIRMED" and board()["events_month"] == 1 and len(board()["upcoming_events"]) == 1
    cancel(client, life)
    pay(client, life, "REFUND", "1000")
    assert (entry()["status"], Decimal(entry()["paid"])) == ("CANCELLED", 70000)
    assert board()["events_month"] == 0 and board()["upcoming_events"] == []


def test_una_fecha_cancelada_se_puede_volver_a_apartar(client, life, db):
    cancel(client, life)
    lead = Lead(tenant_id=life["tid"], first_name="Nueva", phone="+528119998877")
    db.add(lead)
    db.commit()
    r = internal(client, "tools/check-availability", tenant_id=str(life["tid"]), args={"date": life["day"].isoformat()})
    assert [f["name"] for f in r.json()["free"]] == ["Salón Gran Imperial"]
    q = client.post("/api/v1/quotations", json={"lead_id": str(lead.id)}, headers=life["h"]).json()
    client.patch(f"/api/v1/quotations/{q['id']}", json={"event_date": life["day"].isoformat(), "location_id": life["loc"]["id"]}, headers=life["h"])
    assert client.post(f"/api/v1/quotations/{q['id']}/hold", headers=life["h"]).status_code == 200
    assert db.scalar(select(DateHold.status)) == HoldStatus.ACTIVE


# ---------- cerrar (A10) ----------
def test_cerrar_concilia_aforo_y_extras_y_programa_la_encuesta(client, life, db, freeze):
    item = DecorationCatalog(tenant_id=life["tid"], sku="HX-1", item_name="Hora extra de salón", category="RENTA_RECINTO", unit_price=Decimal("8000"),
                             charge_unit=ChargeUnit.POR_HORA)
    db.add(item)
    db.commit()
    extras = [{"catalog_item_id": str(item.id), "quantity": "1.5"}]
    r = close(client, life)
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "EVENT_NOT_HELD_YET")  # B5 · Q30
    freeze(at(life["day"], 23))
    before = client.get(url(life, "closure"), headers=life["h"]).json()
    assert (before["contracted"], before["threshold"], before["balance"], before["can_close"], before["can_cancel"]) == (220, 231, "30000.00", True, False)
    preview = client.post(url(life, "closure/preview"), json={"attendance": 233, "extras": extras}, headers=life["h"]).json()
    assert (preview["excess_guests"], preview["subtotal"], preview["tax"], preview["total"]) == (2, "14300.00", "2288.00", "16588.00")
    done = close(client, life, 233, extras).json()  # Q39: se cierra aunque quede saldo
    assert done["closure"] == preview and datetime.fromisoformat(done["survey_due_at"]) == at(life["day"] + timedelta(days=1), 10)
    item.unit_price = Decimal("9999")
    db.commit()
    again = close(client, life, 1).json()  # Q40: no se corrige
    assert again["replayed"] is True and again["closure"] == preview
    assert cancel(client, life).json()["detail"]["code"] == "EVENT_CLOSED"
    assert pay(client, life, "FINAL", "30000").status_code == 201  # el cobro del saldo sigue (P-16)


def reopen(client, life, h=None):
    return client.post(url(life, "reopen"), headers=h or life["h"])


def test_reabrir_deja_corregir_el_cierre_sin_cambiar_los_precios_ya_cobrados(client, life, db, freeze):
    """MrM 24/12/2026: alguien llegó después de cerrar."""
    item = DecorationCatalog(tenant_id=life["tid"], sku="HX-1", item_name="Hora extra de salón", category="RENTA_RECINTO", unit_price=Decimal("8000"),
                             charge_unit=ChargeUnit.POR_HORA)
    db.add(item)
    db.commit()
    freeze(at(life["day"], 23))
    assert reopen(client, life).json()["detail"]["code"] == "EVENT_NOT_CLOSED"
    extras = [{"catalog_item_id": str(item.id), "quantity": "1.5"}]
    first = close(client, life, 231, extras).json()["closure"]
    assert reopen(client, life).json()["replayed"] is False
    assert reopen(client, life).json()["replayed"] is True
    now = client.get(url(life, "closure"), headers=life["h"]).json()
    assert (now["event"]["status"], now["can_close"], now["closure"], now["closed_at"], now["previous_closure"]) == ("CONFIRMED", True, None, None, first)
    item.unit_price, item.archived_at = Decimal("9999"), at(life["day"])
    db.commit()
    second = close(client, life, 233, extras).json()
    assert (second["replayed"], second["closure"]["excess_guests"], second["closure"]["total"], second["previous_closure"]) == (False, 2, "16588.00", None)
    log = [a["description"] for a in client.get(f"/api/v1/crm/leads/{life['lead_id']}/activity", headers=life["h"]).json()]
    assert any("Reabrió el evento" in t and "231 asistentes" in t for t in log)


def test_solo_el_admin_del_salon_reabre_y_nunca_un_cancelado(client, life, db, freeze, make_user):
    freeze(at(life["day"], 23))
    close(client, life)
    sales = make_user(role=UserRole.SALES, tenant=db.get(Tenant, life["tid"]))[1]
    other = make_user(role=UserRole.ADMIN)[1]
    assert [reopen(client, life, h).status_code for h in (sales, life["host_h"], other)] == [403, 403, 404]
    freeze(at(life["day"] + timedelta(days=90)))  # P-45 borra los datos ese día, y solo de eventos cerrados
    assert reopen(client, life).json()["detail"]["code"] == "REOPEN_TOO_LATE"
    freeze(at(life["day"] + timedelta(days=89)))
    assert reopen(client, life).status_code == 200


def test_un_evento_cancelado_no_se_reabre(client, life):
    cancel(client, life)
    assert reopen(client, life).json()["detail"]["code"] == "EVENT_NOT_CLOSED"


def test_cerrar_rechaza_un_evento_cancelado_y_un_insumo_ajeno(client, life, db, freeze, make_user):
    other, _ = make_user(role=UserRole.ADMIN)
    foreign = DecorationCatalog(tenant_id=other.tenant_id, sku="AJ-1", item_name="Ajeno", category="RENTA_RECINTO", unit_price=Decimal("1"), charge_unit=ChargeUnit.POR_HORA)
    db.add(foreign)
    db.commit()
    freeze(at(life["day"]))
    assert close(client, life, 1, [{"catalog_item_id": str(foreign.id), "quantity": 1}]).status_code == 422
    freeze(at(life["day"] - timedelta(days=5)))
    cancel(client, life)
    freeze(at(life["day"]))
    assert close(client, life).json()["detail"]["code"] == "EVENT_CANCELLED"


def test_q30_a01_avisa_los_eventos_por_cerrar(client, life, freeze):
    freeze(at(life["day"] + timedelta(days=1)))
    board = lambda: client.get("/api/v1/dashboard/summary", headers=life["h"]).json()["events_to_close"]  # noqa: E731
    assert [e["id"] for e in board()] == [life["eid"]]
    close(client, life)
    assert board() == []


# ---------- encuesta (C05) ----------
@pytest.fixture
def closed(client, life, db, freeze):
    """Evento cerrado con López confirmado y Mateo sin confirmar; el reloj queda a las 10:01 del día siguiente."""
    setup_guests(client, life)
    confirm(client, life, db, LOPEZ)
    freeze(at(life["day"], 23))
    assert close(client, life).status_code == 200
    assert internal(client, "surveys/due").json()["items"] == []  # todavía no son las 10:00
    freeze(at(life["day"] + timedelta(days=1), 10, 1))
    return life


def comment(client, life, survey_id, text, **over):
    return internal(client, "surveys/comment", **{"tenant_id": str(life["tid"]), "phone": LOPEZ, "survey_id": survey_id, "text": text, **over})


def due(client):
    return internal(client, "surveys/due").json()["items"]


def survey_tap(client, life, phone, tap_id):
    return internal(client, "surveys/tap", tenant_id=str(life["tid"]), phone=phone, tap=tap_id)


def test_la_encuesta_sale_una_vez_por_destinatario_y_sus_respuestas_se_ven_en_a10(client, closed, db):
    items = due(client)
    assert [i["phone"] for i in items] == [HOST, LOPEZ]  # Q37: primero el anfitrión; Mateo no confirmó
    assert items[1]["vars"] == {"name": "Familia López", "event": "la boda de Camila y Andrés", "location": "Salón Gran Imperial"}
    sid = items[1]["survey_id"]
    with ThreadPoolExecutor(2) as pool:  # B7: dos ticks con la misma fila
        codes = sorted(f.result().status_code for f in [pool.submit(authorize_survey, client, closed, sid) for _ in range(2)])
    assert codes == [200, 403] and [i["phone"] for i in due(client)] == [HOST]
    assert survey_tap(client, closed, MATEO, f"enc:{sid}:salon:5").status_code == 404
    for answer in ("salon:5", "banquet:4", "service:2"):
        assert survey_tap(client, closed, LOPEZ, f"enc:{sid}:{answer}").status_code == 200
    assert authorize_survey(client, closed, sid, "ANSWER").status_code == 200
    assert [comment(client, closed, sid, "ajeno", **bad).status_code for bad in ({"phone": MATEO}, {"tenant_id": str(uuid.uuid4())})] == [404, 404]
    assert comment(client, closed, sid, "Faltó hielo").json()["message"] == {"text": survey_flow.THANKS_TEXT}
    assert comment(client, closed, sid, "Faltó hielo").status_code == 200  # el broker lo reintenta: no se duplica
    assert comment(client, closed, sid, "y el DJ llegó tarde").json() == {"survey_id": sid, "message": None, "phase": "DONE"}  # sin contestarle otra vez
    assert survey_tap(client, closed, LOPEZ, f"enc:{sid}:service:2").json()["message"] == {"text": survey_flow.CHANGED_TEXT}  # ya comentó
    got = client.get(url(closed, "survey"), headers=closed["h"]).json()
    assert (got["recipients"], got["sent"], got["answered"], got["averages"]) == (2, 1, 1, {"salon": 5.0, "banquet": 4.0, "service": 2.0})
    assert got["responses"] == [{"recipient": "Familia López", "is_host": False, "salon": 5, "banquet": 4, "service": 2, "comment": "Faltó hielo\ny el DJ llegó tarde"}]


def test_reabrir_detiene_las_encuestas_por_salir_y_no_repite_ni_pierde_las_que_ya_salieron(client, closed, db, freeze):
    host, guest = due(client)
    assert authorize_survey(client, closed, guest["survey_id"]).status_code == 200
    reopen(client, closed)
    assert due(client) == [] and authorize_survey(client, closed, host["survey_id"]).status_code == 403
    assert survey_tap(client, closed, LOPEZ, f"enc:{guest['survey_id']}:salon:5").status_code == 200  # ya la tenía en su chat
    assert close(client, closed).json()["survey_due_at"] is not None
    freeze(at(closed["day"] + timedelta(days=2), 10, 1))
    assert [i["survey_id"] for i in due(client)] == [host["survey_id"]]


def test_el_comentario_solo_entra_en_las_24_h(client, closed, freeze):
    sid = due(client)[0]["survey_id"]
    for q in survey_flow.QUESTIONS:
        survey_tap(client, closed, HOST, f"enc:{sid}:{q}:5")
    freeze(at(closed["day"] + timedelta(days=2), 10, 2))
    assert comment(client, closed, sid, "tarde", phone=HOST).status_code == 404
    assert survey_tap(client, closed, HOST, f"enc:{sid}:service:5").json()["message"] == {"text": survey_flow.CHANGED_TEXT}


@pytest.mark.parametrize("answer", ["toque", "comentario"])
def test_lo_que_ya_contesto_no_vuelve_a_salir_aunque_whatsapp_reporte_falla(client, closed, answer):
    sid = due(client)[1]["survey_id"]
    assert authorize_survey(client, closed, sid).status_code == 200
    internal(client, "send-failed", tenant_id=str(closed["tid"]), guest={"survey_id": sid, "purpose": "SURVEY"})
    assert (survey_tap(client, closed, LOPEZ, f"enc:{sid}:salon:5") if answer == "toque" else comment(client, closed, sid, "Rico")).status_code == 200
    assert authorize_survey(client, closed, sid).json()["detail"]["code"] == "ALREADY_SENT"


def test_un_texto_a_media_encuesta_es_el_comentario_y_repite_la_pregunta(client, closed):
    """#72: contestar escribiendo en vez de tocar no crea un lead ni pierde lo que dijo el invitado."""
    sid = due(client)[1]["survey_id"]
    assert comment(client, closed, sid, "Todo muy rico").json()["message"]["text"].endswith("¿Cómo calificas el *salón*?")
    seen = client.get(url(closed, "survey"), headers=closed["h"]).json()
    assert (seen["answered"], [r["comment"] for r in seen["responses"]]) == (1, ["Todo muy rico"])  # A10 lo muestra aunque no califique
    for answer in ("service:5", "banquet:5"):  # en otro orden, "salón" es la que falta
        reply = survey_tap(client, closed, LOPEZ, f"enc:{sid}:{answer}").json()["message"]
    assert reply["buttons"][0]["id"] == f"enc:{sid}:salon:5"
    assert survey_tap(client, closed, LOPEZ, f"enc:{sid}:salon:5").json()["message"] == {"text": survey_flow.CHANGED_TEXT}
    [answer] = client.get(url(closed, "survey"), headers=closed["h"]).json()["responses"]
    assert (answer["salon"], answer["comment"]) == (5, "Todo muy rico")


def test_q37_sin_cupo_no_se_reintenta_y_a10_lo_cuenta(client, closed, db):
    host, guest = due(client)
    assert authorize_survey(client, closed, host["survey_id"]).status_code == 200
    db.get(Tenant, closed["tid"]).max_whatsapp_month = 0  # el cupo se acaba después del anfitrión
    db.commit()
    assert authorize_survey(client, closed, guest["survey_id"]).status_code == 429 and due(client) == []
    got = client.get(url(closed, "survey"), headers=closed["h"]).json()
    assert (got["sent"], got["without_quota"]) == (1, 1)


def test_si_falla_el_proveedor_la_encuesta_se_reintenta_con_tope_y_sin_gastar_cupo(client, closed, db, freeze, make_user):
    """#69: cinco intentos cada vez más separados, y el plan solo paga lo que salió."""
    now, sid = clock.now_utc(), due(client)[1]["survey_id"]
    sent = lambda: sid not in [i["survey_id"] for i in due(client)]  # noqa: E731
    used = lambda: db.scalar(select(func.sum(UsageEvent.quantity)).where(UsageEvent.tenant_id == closed["tid"]))  # noqa: E731
    start, other = used(), make_user(role=UserRole.ADMIN)[0]
    for wait in (10, 20, 40, 80, 160):
        assert authorize_survey(client, closed, sid).status_code == 200 and sent()
        assert send_failed(client, other.tenant_id, survey_id=sid, purpose="SURVEY").status_code == 200 and used() == start + 1  # de otro salón
        for _ in range(2):  # el broker repite el aviso de falla
            send_failed(client, closed["tid"], survey_id=sid, purpose="SURVEY")
        assert used() == start and sent()
        assert authorize_survey(client, closed, sid).json()["detail"]["code"] == "RETRY_LATER"  # otro envío con una lista vieja
        now += timedelta(minutes=wait)
        freeze(now)
        assert sent() is (wait == 160)
    got = client.get(url(closed, "survey"), headers=closed["h"]).json()
    assert (got["sent"], got["without_quota"], got["failed"], got["phase"]) == (0, 0, 1, "SENDING")


def test_la_encuesta_ya_no_sale_a_los_2_dias(client, closed, freeze):
    assert due(client)
    freeze(at(closed["day"] + timedelta(days=3), 10, 1))
    assert due(client) == [] and client.get(url(closed, "survey"), headers=closed["h"]).json()["phase"] == "EXPIRED"


def test_un_salon_apagado_o_con_muchos_invitados_no_detiene_a_los_demas(client, closed, db, monkeypatch, make_user):
    """#70: cada salón tiene su tope por vuelta y su turno; el que no tiene el módulo no ocupa lugar."""
    monkeypatch.setattr(outgoing, "BATCH_PER_TENANT", 2)
    big, off = [make_user(role=UserRole.ADMIN)[0] for _ in range(2)]
    db.get(Tenant, off.tenant_id).modules = []
    day = closed["day"]
    for user in (big, off):
        loc = Location(tenant_id=user.tenant_id, name="Otro salón")
        db.add(loc)
        db.flush()
        event = make_event(db, user.tenant_id, str(loc.id), days=(day - TODAY).days - 1, title="Otro")
        event.status, event.closed_at, event.closure_json, event.survey_due_at = EventStatus.CLOSED, clock.now_utc(), {}, clock.now_utc() - timedelta(hours=20)
        guests = [Guest(event_id=event.id, first_name=f"G{i}", phone=f"+52815550{i:04}", rsvp_status=RsvpStatus.CONFIRMED) for i in range(5)]
        db.add_all(guests)
        db.flush()
        db.add_all(SurveyResponse(tenant_id=user.tenant_id, event_id=event.id, guest_id=g.id) for g in guests)
    db.commit()
    tenants = [i["tenant_id"] for i in due(client)]
    assert sorted(tenants) == sorted([str(big.tenant_id), str(closed["tid"])] * 2) and tenants[0] != tenants[1]


@pytest.mark.parametrize("days,sent", [(7, True), (8, False)])
def test_la_encuesta_no_sale_si_el_evento_se_cierra_mas_de_7_dias_despues(client, life, db, freeze, days, sent):
    setup_guests(client, life)
    confirm(client, life, db, LOPEZ)
    survey = lambda: client.get(url(life, "survey"), headers=life["h"]).json()["phase"]  # noqa: E731
    freeze(at(life["day"] + timedelta(days=days), 23, 30))  # ya es otro día en UTC: cuenta la fecha del salón
    assert survey() == ("UNSCHEDULED" if sent else "TOO_LATE")
    assert client.get(url(life, "closure"), headers=life["h"]).json()["sends_survey"] is sent
    assert close(client, life).status_code == 200
    freeze(at(life["day"] + timedelta(days=days + 1), 10, 1))
    assert len(due(client)) == (2 if sent else 0)
    assert survey() == ("SENDING" if sent else "TOO_LATE")


def test_cierre_y_encuesta_por_rol(client, closed, db, make_user):
    sales = make_user(role=UserRole.SALES, tenant=db.get(Tenant, closed["tid"]))[1]
    body = {"attendance": 1}
    for path, payload in (("closure", None), ("survey", None), ("cancellation", None), ("closure/preview", body), ("close", body)):
        call = lambda h: client.post(url(closed, path), json=payload, headers=h) if payload else client.get(url(closed, path), headers=h)  # noqa: B023, E731
        assert call(closed["host_h"]).status_code == 403
        assert call(sales).status_code == (403 if path == "cancellation" else 200)


def test_el_anfitrion_que_tambien_es_invitado_recibe_una_sola(client, life, db, freeze):
    setup_guests(client, life, [["Camila", "81 1000 0000", None, None, 2]])
    guest = db.scalar(select(Guest))
    guest.phone, guest.rsvp_status = HOST, RsvpStatus.CONFIRMED
    db.commit()
    freeze(at(life["day"], 23))
    close(client, life)
    freeze(at(life["day"] + timedelta(days=1), 11))
    assert [i["phone"] for i in due(client)] == [HOST]


# ---------- P-45 ----------
def retention(client):
    return {e["event_id"]: e for e in internal(client, "retention/due").json()["events"]}


def test_p45_borra_telefonos_alergias_y_comentarios_90_dias_despues(client, closed, db, freeze):
    sid = due(client)[1]["survey_id"]
    for q in survey_flow.QUESTIONS:
        survey_tap(client, closed, LOPEZ, f"enc:{sid}:{q}:5")
    comment(client, closed, sid, "Gracias")
    guest = db.scalar(select(Guest).where(Guest.phone == LOPEZ))
    guest.allergies = "nuez"
    db.commit()
    freeze(at(closed["day"] + timedelta(days=89), 23))
    assert retention(client) == {}
    freeze(at(closed["day"] + timedelta(days=90), 0, 5))
    item = retention(client)[closed["eid"]]
    assert sorted(item["phones"]) == sorted([LOPEZ, MATEO])
    assert internal(client, f"retention/{closed['eid']}/done").json() == {"purged": True}
    assert internal(client, f"retention/{closed['eid']}/done").json() == {"purged": False} and retention(client) == {}
    guest = fresh(db, Guest, guest.id)
    assert (guest.first_name, guest.phone, guest.allergies) == ("Familia López", None, None)
    survey = fresh(db, SurveyResponse, sid)
    assert (survey.salon, survey.comment) == (5, None)
    assert survey_tap(client, closed, LOPEZ, f"enc:{sid}:salon:1").status_code == 404


def test_b8_p45_nunca_toca_un_evento_que_nadie_cerro(client, life, db, freeze):
    setup_guests(client, life)
    freeze(at(life["day"] + timedelta(days=400)))
    assert retention(client) == {} and internal(client, f"retention/{life['eid']}/done").json() == {"purged": False}
    close(client, life)  # B10: se cierra tarde y la encuesta sale antes del borrado
    assert retention(client) == {}
    freeze(at(life["day"] + timedelta(days=402), 10))
    assert set(retention(client)) == {life["eid"]}


def test_b9_q35_no_se_borra_la_conversacion_de_un_lead_ni_de_otro_evento(client, life, db, freeze):
    setup_guests(client, life, [["López", "81 1234 5678", None, None, 1], ["Mateo", "81 2981 7712", None, None, 1],
                                ["Lead", "81 5555 0001", None, None, 1], ["Contacto", "81 5555 0002", None, None, 1], ["Sola", "81 5555 0003", None, None, 1]])
    other = make_event(db, life["tid"], life["loc"]["id"], days=125, title="Otro")
    db.add_all([Guest(event_id=other.id, first_name="López otra vez", phone=LOPEZ), Lead(tenant_id=life["tid"], first_name="L", phone="+528155550001")])
    channel = WaChannel(tenant_id=life["tid"], provider="SIMULATOR", phone_number_id="sim-x")
    db.add(channel)
    db.flush()
    db.add(WaContact(tenant_id=life["tid"], channel_id=channel.id, phone="+528155550002", lead_id=life["lead_id"]))
    db.commit()
    cancel(client, life)
    freeze(at(life["day"] + timedelta(days=90)))
    assert sorted(retention(client)[life["eid"]]["phones"]) == ["+528129817712", "+528155550003"]
    internal(client, f"retention/{life['eid']}/done")
    assert db.scalar(select(func.count()).select_from(Guest).where(Guest.phone.is_not(None))) == 1  # solo la fila del otro evento
    # el otro evento también termina: entonces sí se borra la conversación compartida
    client.post(f"/api/v1/events/{other.id}/close", json={"attendance": 1}, headers=life["h"])
    freeze(at(life["day"] + timedelta(days=200)))
    assert retention(client)[str(other.id)]["phones"] == [LOPEZ]


def test_p45_dos_eventos_que_vencen_juntos_no_se_protegen_entre_si(client, life, db, freeze):
    setup_guests(client, life)
    other = make_event(db, life["tid"], life["loc"]["id"], days=121, title="Otro")
    db.add(Guest(event_id=other.id, first_name="López otra vez", phone=LOPEZ))
    db.commit()
    cancel(client, life)
    client.post(f"/api/v1/events/{other.id}/cancel", json={"reason": "x"}, headers=life["h"])
    freeze(at(life["day"] + timedelta(days=100)))
    assert any(LOPEZ in e["phones"] for e in retention(client).values())


def test_las_rutas_internas_piden_firma(client, life):
    for path in ("surveys/due", "surveys/tap", "surveys/comment", "cancel-notices/due", "send-failed",
                 "retention/due", f"retention/{life['eid']}/done"):
        assert client.post(f"/api/v1/internal/whatsapp/{path}", json={}).status_code == 401
