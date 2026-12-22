"""#64: toda ruta que modifica un borrador toma el candado de la cotización antes de revisar que sigue en DRAFT.

Cruce forzado, sin suerte: enviar se detiene ya con su candado, entra la otra petición y enviar solo sigue
cuando ella ya terminó o está esperando un candado en PostgreSQL. SRS §4 QUOTATIONS · Operativo §2.2.
"""
import threading
import time
import uuid
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, text

from app.db import engine
from app.main import app
from app.models import BusinessRules
from app.routers import quotations
from tests.conftest import callback
from tests.test_commercial_flow import DAY, Q, env  # noqa: F401  (fixture)
from tests.test_photos import salon  # noqa: F401  (fixture)
from tests.test_renders import _listo, cotizacion, last_render, lista, pedir  # noqa: F401  (fixtures)


def _alguien_espera_candado() -> bool:
    with engine.connect() as c:
        return bool(c.scalar(text("SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock'")))


def _hilo(fn):
    salida = []
    hilo = threading.Thread(target=lambda: salida.append(fn(TestClient(app))), daemon=True)
    hilo.start()
    return hilo, salida


@contextmanager
def _enviando(monkeypatch, qid, h):
    detenido, seguir = threading.Event(), threading.Event()
    original = quotations.log

    def log(db, lead, user, kind, description):
        if description.startswith("Envió"):
            detenido.set()
            assert seguir.wait(20)
        original(db, lead, user, kind, description)

    monkeypatch.setattr(quotations, "log", log)
    hilo, salida = _hilo(lambda c: c.post(f"{Q}/{qid}/send", headers=h))
    assert detenido.wait(10)
    otras = []

    def cruzar(fn):
        otra, respuesta = _hilo(fn)
        limite = time.monotonic() + 10
        while otra.is_alive() and not _alguien_espera_candado():
            assert time.monotonic() < limite, "la petición ni terminó ni quedó esperando un candado"
            time.sleep(0.02)
        otras.append(otra)
        return respuesta

    try:
        yield cruzar
    finally:
        seguir.set()
        for t in (hilo, *otras):
            t.join(20)
    assert salida[0].status_code == 200, salida[0].text


def _sin_iva(client, h_admin):
    rules = client.get("/api/v1/business-rules", headers=h_admin).json()
    rules.pop("updated_at")
    assert client.put("/api/v1/business-rules", json={**rules, "tax_percentage": "0"}, headers=h_admin).status_code == 200


EDICIONES = {
    "patch": lambda c, h, q: c.patch(f"{Q}/{q['id']}", json={"guest_count": 250}, headers=h),
    "add_item": lambda c, h, q: c.post(f"{Q}/{q['id']}/items", json={"catalog_item_id": q["items"][0]["catalog_item_id"], "quantity": "1"}, headers=h),
    "update_item": lambda c, h, q: c.patch(f"{Q}/{q['id']}/items/{q['items'][0]['id']}", json={"quantity": "3"}, headers=h),
    "delete_item": lambda c, h, q: c.delete(f"{Q}/{q['id']}/items/{q['items'][0]['id']}", headers=h),
    "calculate": lambda c, h, q: c.post(f"{Q}/{q['id']}/calculate", headers=h),
    "get": lambda c, h, q: c.get(f"{Q}/{q['id']}", headers=h),
}


@pytest.mark.parametrize("sin_reglas", [False, True], ids=["con_reglas", "sin_reglas"])
@pytest.mark.parametrize("ruta", EDICIONES)
def test_editar_mientras_se_envia_no_cambia_la_propuesta(client, env, db, monkeypatch, ruta, sin_reglas):
    h = env["h"]
    _, q = env["quotation"](day=DAY, send=False)
    item = client.get(f"{Q}/{q['id']}", headers=h).json()["items"][0]
    q = client.post(f"{Q}/{q['id']}/items", json={"catalog_item_id": item["catalog_item_id"], "quantity": "2"}, headers=h).json()
    if sin_reglas:  # get_rules las crea con commit, que soltaría un candado ya tomado
        db.execute(delete(BusinessRules))
        db.commit()

    with _enviando(monkeypatch, q["id"], h) as cruzar:
        _sin_iva(client, env["h_admin"])
        respuesta = cruzar(lambda c: EDICIONES[ruta](c, h, q))

    final = client.get(f"{Q}/{q['id']}", headers=h).json()
    assert final["status"] == "SENT"
    assert final["total"] == final["breakdown"]["total"]
    assert [i["line_total"] for i in final["items"]] == [i["line_total"] for i in q["items"]]
    assert respuesta[0].status_code == (200 if ruta == "get" else 409), respuesta[0].text


def _enviable(client, lista, cotizacion):
    h = lista["salon"]["sales"]
    qid = cotizacion["id"]
    assert client.post(f"{Q}/{qid}/items", json={"catalog_item_id": lista["menu"], "quantity": "100"}, headers=h).status_code == 201
    r = client.patch(f"{Q}/{qid}", json={"event_date": DAY, "location_id": lista["salon"]["loc"]}, headers=h)
    assert r.status_code == 200, r.text
    return h, qid


@pytest.mark.parametrize("ruta", ["adjuntar", "cache"])
def test_render_pedido_mientras_se_envia_no_se_adjunta(client, lista, queue, cotizacion, monkeypatch, ruta):
    h, qid = _enviable(client, lista, cotizacion)
    render_id = _listo(client, lista, queue, "silla")
    peticiones = {
        "adjuntar": lambda c: c.post(f"{Q}/{qid}/renders/{render_id}", headers=h),
        "cache": lambda c: pedir(c, lista, "silla", quotation_id=qid),
    }

    with _enviando(monkeypatch, qid, h) as cruzar:
        respuesta = cruzar(peticiones[ruta])

    assert respuesta[0].status_code == 409, respuesta[0].text
    assert client.get(f"{Q}/{qid}/renders", headers=h).json() == []


def test_render_que_termina_mientras_se_envia_no_se_adjunta(client, lista, queue, cotizacion, monkeypatch):
    h, qid = _enviable(client, lista, cotizacion)
    pedir(client, lista, "silla", quotation_id=qid)
    job = last_render(queue)["job_id"]

    with _enviando(monkeypatch, qid, h) as cruzar:
        cruzar(lambda c: callback(c, job, status="DONE", provider_used="LOCAL", duration_ms=1000, result={}))

    assert client.get(f"{Q}/{qid}/renders", headers=h).json() == []
