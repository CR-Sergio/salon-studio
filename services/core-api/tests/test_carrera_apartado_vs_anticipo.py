"""Fix #46: un apartado ACTIVE de A y un EVENT de B el mismo recinto y día no pueden coexistir.

Carrera real contra PostgreSQL (dos sesiones/hilos), sin simular la lectura: `ensure_date_free` debe serializar por recinto y fecha.
"""
import threading
import uuid
from datetime import timedelta

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import clock
from app.db import SessionLocal
from app.main import app
from app.agenda import ensure_date_free
from app.models import DateHold, Event, HoldStatus, Quotation
from tests.test_commercial_flow import Q, env  # noqa: F401  (fixture)


def test_ensure_date_free_espera_al_que_ya_decide_esa_fecha(env, db):  # SRS §4 DATE_HOLDS / EVENTS
    _, qa = env["quotation"]("Ana")
    _, qb = env["quotation"]("Beto")
    a, b = (db.get(Quotation, uuid.UUID(q["id"])) for q in (qa, qb))
    resultado: dict = {}

    def beto():
        with SessionLocal() as sb:
            try:
                ensure_date_free(sb, b.location_id, b.event_date, b.lead_id)
                resultado["codigo"] = None
            except HTTPException as e:
                resultado["codigo"] = e.status_code

    with SessionLocal() as sa:
        ensure_date_free(sa, a.location_id, a.event_date, a.lead_id)
        hilo = threading.Thread(target=beto)
        hilo.start()
        hilo.join(timeout=1.5)
        sa.add(DateHold(tenant_id=a.tenant_id, location_id=a.location_id, lead_id=a.lead_id, hold_date=a.event_date,
                        expires_at=clock.now_utc() + timedelta(hours=48)))
        sa.commit()
    hilo.join(timeout=10)
    assert resultado == {"codigo": 409}


def test_apartado_y_anticipo_en_paralelo_nunca_dejan_apartado_y_evento(env):
    h = env["h"]
    for ronda in range(6):
        dia = (clock.today_in(clock.DEFAULT_TIMEZONE) + timedelta(days=300 + ronda)).isoformat()
        la, qa = env["quotation"]("Ana", day=dia)
        _, qb = env["quotation"]("Beto", day=dia)
        TestClient(app).post(f"{Q}/{qb['id']}/accept", headers=h)
        barrera = threading.Barrier(2)
        codigos: list = [None, None]

        def llamar(i, ruta, **kw):
            with TestClient(app) as c:
                barrera.wait()
                codigos[i] = c.post(ruta, headers=h, **kw).status_code

        hilos = [threading.Thread(target=llamar, args=(0, f"{Q}/{qa['id']}/hold")),
                 threading.Thread(target=llamar, args=(1, f"{Q}/{qb['id']}/payments"), kwargs={"json": {"kind": "DEPOSIT", "amount": "34800"}})]
        [x.start() for x in hilos]
        [x.join() for x in hilos]
        with SessionLocal() as s:
            apartado = s.scalar(select(func.count()).select_from(DateHold).where(
                DateHold.lead_id == uuid.UUID(la["id"]), DateHold.status == HoldStatus.ACTIVE))
            evento = s.scalar(select(func.count()).select_from(Event).where(Event.quotation_id == uuid.UUID(qb["id"])))
        assert not (apartado and evento), (ronda, codigos)
