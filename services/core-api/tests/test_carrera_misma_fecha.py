"""Fix #8: el perdedor de una carrera por recinto y fecha recibe 409 (o B04 200 con date_held_by_other), nunca 500.

La carrera se simula con `ensure_date_free` ciego: ve la fecha libre, y es el índice único de la base el que frena al segundo.
"""
import uuid

from app import proposals
from tests.test_commercial_flow import Q, env  # noqa: F401  (fixture)


def _ciego(monkeypatch):
    monkeypatch.setattr("app.routers.quotations.ensure_date_free", lambda *a, **k: None)  # SRS §4 DATE_HOLDS / EVENTS


def test_apartar_la_misma_fecha_a_la_vez_responde_409(client, env, monkeypatch):
    h = env["h"]
    _, qa = env["quotation"]("Ana")
    _, qb = env["quotation"]("Beto")
    assert client.post(f"{Q}/{qa['id']}/hold", headers=h).status_code == 200
    _ciego(monkeypatch)
    r = client.post(f"{Q}/{qb['id']}/hold", headers=h)
    assert r.status_code == 409, r.text
    assert "Otra operación acaba de tomar ese recinto y fecha" in r.json()["detail"]


def test_anticipo_de_la_misma_fecha_a_la_vez_responde_409(client, env, monkeypatch):
    h = env["h"]
    _, qa = env["quotation"]("Ana")
    client.post(f"{Q}/{qa['id']}/accept", headers=h)
    assert client.post(f"{Q}/{qa['id']}/payments", json={"kind": "DEPOSIT", "amount": "34800"}, headers=h).json()["event_id"]
    _, qb = env["quotation"]("Beto")
    client.post(f"{Q}/{qb['id']}/accept", headers=h)
    _ciego(monkeypatch)
    r = client.post(f"{Q}/{qb['id']}/payments", json={"kind": "DEPOSIT", "amount": "34800"}, headers=h)
    assert r.status_code == 409, r.text
    assert client.get(f"{Q}/{qb['id']}", headers=h).json()["payments"] == []


def test_b04_pierde_la_carrera_y_responde_200_con_fecha_tomada(client, env, monkeypatch):
    h = env["h"]
    _, qa = env["quotation"]("Ana")
    client.post(f"{Q}/{qa['id']}/hold", headers=h)
    _, qb = env["quotation"]("Beto")
    token = proposals.sign(uuid.UUID(qb["id"]))
    _ciego(monkeypatch)
    monkeypatch.setattr("app.routers.public.taken_by_other", lambda *a, **k: False)
    r = client.post(f"/api/v1/public/proposals/{token}/accept", json={"accept_terms": True})
    assert r.status_code == 200, r.text
    assert (r.json()["status"], r.json()["date_held_by_other"], r.json()["hold_expires_at"]) == ("ACCEPTED", True, None)
