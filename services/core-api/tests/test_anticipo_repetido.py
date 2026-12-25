"""Issue #102 · Operativo §2.3, DEC P-16 y #19: el anticipo se cobra una vez y un lead tiene un solo apartado vigente."""
import threading
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.models import DateHold, HoldStatus
from app.routers import quotations
from tests.test_commercial_flow import Q, env  # noqa: F401  (fixture)


def _accepted(client, env):
    _, q = env["quotation"]()
    r = client.post(f"{Q}/{q['id']}/accept", headers=env["h"])
    assert r.status_code == 200, r.text
    return q["id"], float(r.json()["breakdown"]["payments"][0]["amount"])


def test_el_segundo_vendedor_no_cobra_otra_vez_el_anticipo(client, env):  # noqa: F811
    qid, deposit = _accepted(client, env)
    body = {"kind": "DEPOSIT", "amount": str(deposit)}
    assert client.post(f"{Q}/{qid}/payments", json=body, headers=env["h"]).status_code == 201

    r = client.post(f"{Q}/{qid}/payments", json=body, headers=env["h_admin"])

    assert r.status_code == 409, r.text
    assert "anticipo" in r.json()["detail"].lower()
    assert len(client.get(f"{Q}/{qid}", headers=env["h"]).json()["payments"]) == 1


def test_el_anticipo_en_partes_se_sigue_pudiendo_pagar(client, env):  # noqa: F811
    qid, deposit = _accepted(client, env)
    part = {"kind": "DEPOSIT", "amount": str(deposit / 2)}
    first, second, third = (client.post(f"{Q}/{qid}/payments", json=part, headers=env["h"]) for _ in range(3))

    assert [first.status_code, second.status_code, third.status_code] == [201, 201, 409]
    assert second.json()["event_id"]
    rest = client.post(f"{Q}/{qid}/payments", json={"kind": "SECOND", "amount": "100"}, headers=env["h"])
    assert rest.status_code == 201, rest.text


def test_dos_apartados_a_la_vez_del_mismo_lead_dejan_uno(client, env, db, monkeypatch):  # noqa: F811
    h = env["h"]
    lead, q = env["quotation"](send=False)
    other = client.post(Q, json={"lead_id": lead["id"]}, headers=h).json()
    client.patch(f"{Q}/{other['id']}", json={"event_date": "2028-02-05"}, headers=h)

    # get_rules es lo primero que corre entre "buscar apartados anteriores" y "crear el nuevo": ahí se esperan los dos.
    meet, seen, real = threading.Barrier(2), threading.local(), quotations.get_rules

    def wait_for_the_other(*args, **kwargs):
        if not getattr(seen, "done", False):
            seen.done = True
            try:
                meet.wait(timeout=3)
            except threading.BrokenBarrierError:
                pass  # el otro está esperando su turno
        return real(*args, **kwargs)

    monkeypatch.setattr(quotations, "get_rules", wait_for_the_other)
    codes = []
    clicks = [threading.Thread(target=lambda i=i: codes.append(TestClient(app).post(f"{Q}/{i}/hold", headers=h).status_code))
              for i in (q["id"], other["id"])]
    for t in clicks:
        t.start()
    for t in clicks:
        t.join()

    assert codes == [200, 200]
    active = db.scalars(select(DateHold).where(DateHold.lead_id == uuid.UUID(lead["id"]), DateHold.status == HoldStatus.ACTIVE)).all()
    assert len(active) == 1
