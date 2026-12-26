"""Ronda 7 · repaso de #102, #103 y #108: cobros, archivado y cupo de renders.

Operativo §2.2 (cupón, vigencia), §2.3 (anticipo, aceptación en línea) · SRS §2.4 · P-25, P-32.
"""
import threading
import uuid
from datetime import timedelta

from fastapi.testclient import TestClient

from app import ai, proposals
from app.db import SessionLocal
from app.main import app
from app.models import Quotation, QuotationStatus, Tenant
from app.routers import public
from app.routers import quotations as quotations_router
from tests.test_commercial_flow import Q, env, hoy  # noqa: F401  (fixture)
from tests.test_photos import salon  # noqa: F401  (fixture)
from tests.test_r7_archivar import L, cruzar
from tests.test_render_muerto import envejecer
from tests.test_renders import lista, pedir, usage  # noqa: F401  (fixtures)


def _cupon_y_dos_cotizaciones(client, env):  # noqa: F811
    """(lead, id menor, id mayor): archivar bloquea las cotizaciones del lead en orden de id."""
    lead, first = env["quotation"]("Ana", send=False)
    second = client.post(Q, json={"lead_id": lead["id"]}, headers=env["h"]).json()
    r = client.post("/api/v1/coupons", json={"code": "UNICO", "discount_percentage": "10", "max_uses": 1}, headers=env["h_admin"])
    assert r.status_code == 201, r.text
    low, high = sorted([first["id"], second["id"]])
    if high == second["id"]:
        item = client.get("/api/v1/catalog/items", headers=env["h"]).json()[0]["id"]
        client.post(f"{Q}/{high}/items", json={"catalog_item_id": item, "quantity": "1"}, headers=env["h"])
        client.patch(f"{Q}/{high}", json={"event_date": first["event_date"], "location_id": env["loc"]["id"]}, headers=env["h"])
    return lead, low, high


def _enviada_y_vencida(db, quotation_id, coupon_id=None):
    row = db.get(Quotation, uuid.UUID(quotation_id))
    row.status, row.valid_until = QuotationStatus.SENT, hoy() - timedelta(days=1)
    row.breakdown_json, row.coupon_id = {"payments": []}, coupon_id
    db.commit()


def test_enviar_con_cupon_mientras_se_archiva_no_se_interbloquea(client, env, db, monkeypatch):  # noqa: F811
    lead, expired, draft = _cupon_y_dos_cotizaciones(client, env)
    assert client.patch(f"{Q}/{draft}", json={"coupon_code": "UNICO"}, headers=env["h"]).status_code == 200
    _enviada_y_vencida(db, expired)
    codes = cruzar(monkeypatch, quotations_router, "_check_coupon_valid",
                   lambda c: c.post(f"{Q}/{draft}/send", headers=env["h"]),
                   lambda c: c.delete(f"{L}/{lead['id']}", headers=env["h_admin"]))
    assert codes == (200, 204)


def test_vencida_bloqueada_por_otro_no_cuenta_en_el_cupon_ni_se_espera(client, env, db):  # noqa: F811
    _, expired, draft = _cupon_y_dos_cotizaciones(client, env)
    coupon = client.get("/api/v1/coupons", headers=env["h"]).json()[0]["id"]
    _enviada_y_vencida(db, expired, uuid.UUID(coupon))
    answer = []
    with SessionLocal() as other:
        other.get(Quotation, uuid.UUID(expired), with_for_update=True)
        request = threading.Thread(target=lambda: answer.append(
            (TestClient(app).patch(f"{Q}/{draft}", json={"coupon_code": "UNICO"}, headers=env["h"]).status_code,
             TestClient(app).get("/api/v1/coupons", headers=env["h"]).json()[0]["uses"],
             TestClient(app).get(Q, headers=env["h"]).status_code)))
        request.start()
        request.join(5)
        answered_while_locked = list(answer)
    request.join(10)
    assert answered_while_locked == [(200, 1, 200)]


def _un_render_al_mes(db, lista):  # noqa: F811
    db.get(Tenant, lista["salon"]["tenant"]).max_renders_month = 1
    db.commit()


def test_consultar_un_render_muerto_lo_da_por_fallido(client, lista, queue, db):  # noqa: F811
    first = pedir(client, lista, "silla").json()
    envejecer(db, first["id"], ai.JOB_TTL_SECONDS + 60)
    got = client.get(f"/api/v1/ai/renders/{first['id']}", headers=lista["salon"]["sales"]).json()
    assert got["status"] == "FAILED" and got["error"]
    assert usage(db, lista["salon"]["tenant"]) == 0


def test_render_muerto_no_retiene_el_cupo_de_otra_combinacion(client, lista, queue, db):  # noqa: F811
    _un_render_al_mes(db, lista)
    first = pedir(client, lista, "silla").json()
    envejecer(db, first["id"], ai.JOB_TTL_SECONDS + 60)
    other = pedir(client, lista, "silla", light="AMBER")
    assert other.status_code == 202, other.text
    assert usage(db, lista["salon"]["tenant"]) == 1


def test_dos_peticiones_a_la_vez_no_reciben_el_render_muerto(client, lista, queue, db, monkeypatch):  # noqa: F811
    first = pedir(client, lista, "silla").json()
    envejecer(db, first["id"], ai.JOB_TTL_SECONDS + 60)
    real, both = ai.expire, threading.Barrier(2)

    def together(*args):
        try:
            both.wait(2)
        except threading.BrokenBarrierError:
            pass
        return real(*args)

    monkeypatch.setattr(ai, "expire", together)
    answers = []
    threads = [threading.Thread(target=lambda: answers.append(pedir(TestClient(app), lista, "silla"))) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert [a.status_code for a in answers] == [202, 202]
    new = {a.json()["id"] for a in answers}
    assert first["id"] not in new
    assert usage(db, lista["salon"]["tenant"]) == len(new)  # el muerto devolvió su cupo una sola vez


def test_con_anticipo_de_cero_el_primer_anticipo_se_registra(client, env):  # noqa: F811
    rules = client.get("/api/v1/business-rules", headers=env["h_admin"]).json()
    rules.pop("updated_at")
    r = client.put("/api/v1/business-rules", json={**rules, "deposit_percentage": "0", "second_payment_percentage": "50",
                                                   "final_payment_percentage": "50"}, headers=env["h_admin"])
    assert r.status_code == 200, r.text
    _, q = env["quotation"]()
    client.post(f"{Q}/{q['id']}/accept", headers=env["h"])
    payment = {"kind": "DEPOSIT", "amount": "1000"}
    first = client.post(f"{Q}/{q['id']}/payments", json=payment, headers=env["h"])
    assert first.status_code == 201, first.text
    assert first.json()["event_id"]
    assert client.post(f"{Q}/{q['id']}/payments", json=payment, headers=env["h"]).status_code == 409


def test_archivado_entre_aceptar_y_apartar_en_B04_no_culpa_a_otro_prospecto(client, env, monkeypatch):  # noqa: F811
    lead, q = env["quotation"]()
    real, done = public.taken_by_other, []

    def archive_first(db, quotation):
        done.append(TestClient(app).delete(f"{L}/{lead['id']}", headers=env["h_admin"]).status_code)
        return real(db, quotation)

    monkeypatch.setattr(public, "taken_by_other", archive_first)
    token = proposals.sign(uuid.UUID(q["id"]))
    r = client.post(f"/api/v1/public/proposals/{token}/accept", json={"accept_terms": True})
    log = [a["description"] for a in client.get(f"{L}/{lead['id']}/activity", headers=env["h"]).json()]
    assert done == [204] and r.status_code == 200, r.text
    assert not any("otro prospecto" in d for d in log), log
    assert r.json()["unavailable"] is True
