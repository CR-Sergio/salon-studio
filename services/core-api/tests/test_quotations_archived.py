"""Cotizador · lead archivado solo se consulta (Operativo §2.6 · leads._editable) · issue #3."""
import pytest

from tests.test_leads import NEW_LEAD
from tests.test_quotations import Q, _add, setup  # noqa: F401

ARCHIVADO = "El lead está archivado"


def _cotizacion(client, setup, phone, avanzar=()):
    h, h_admin = setup["h"], setup["h_admin"]
    lead = client.post("/api/v1/crm/leads", json={**NEW_LEAD, "phone": phone, "guest_count": 50, "tentative_date": "2027-04-10", "preferred_location_id": setup["loc"]["id"]}, headers=h).json()
    qid = client.post(Q, json={"lead_id": lead["id"]}, headers=h).json()["id"]
    _add(client, h, qid, setup["items"]["REN"], "1")
    for paso in avanzar:
        assert client.post(f"{Q}/{qid}/{paso}", headers=h).status_code == 200
    assert client.delete(f"/api/v1/crm/leads/{lead['id']}", headers=h_admin).status_code == 204
    return qid


@pytest.mark.parametrize("avanzar,llamada", [
    ((), lambda c, h, q, it: c.post(f"{Q}/{q}/calculate", headers=h)),
    ((), lambda c, h, q, it: c.patch(f"{Q}/{q}", json={"guest_count": 10}, headers=h)),
    ((), lambda c, h, q, it: _add(c, h, q, it, "1")),
    ((), lambda c, h, q, it: c.post(f"{Q}/{q}/send", headers=h)),
    ((), lambda c, h, q, it: c.post(f"{Q}/{q}/hold", headers=h)),
    (("send",), lambda c, h, q, it: c.post(f"{Q}/{q}/accept", headers=h)),
    (("send", "accept"), lambda c, h, q, it: c.post(f"{Q}/{q}/hold", headers=h)),
    (("send", "accept"), lambda c, h, q, it: c.post(f"{Q}/{q}/payments", json={"kind": "DEPOSIT", "amount": "100"}, headers=h)),
], ids=["calculate", "patch", "item", "send", "hold-borrador", "accept", "hold-aceptada", "pago"])
def test_lead_archivado_no_avanza_la_cotizacion(client, setup, avanzar, llamada):  # noqa: F811
    qid = _cotizacion(client, setup, "5215510000013", avanzar)
    r = llamada(client, setup["h"], qid, setup["items"]["REN"])
    assert r.status_code == 409
    assert r.json()["detail"] == ARCHIVADO
    assert client.get(f"{Q}/{qid}", headers=setup["h"]).status_code == 200
