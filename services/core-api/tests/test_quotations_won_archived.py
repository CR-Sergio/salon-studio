"""Cotizador · un lead WON archivado con evento CONFIRMED sigue cobrando su cotización · issue #3 (veredicto del reviewer)."""
from tests.test_commercial_flow import Q, env  # noqa: F401


def test_lead_won_archivado_sigue_recibiendo_pagos_del_evento(client, env):  # noqa: F811
    h, h_admin = env["h"], env["h_admin"]
    lead, q = env["quotation"]()
    qid = q["id"]
    assert client.post(f"{Q}/{qid}/accept", headers=h).status_code == 200
    q = client.post(f"{Q}/{qid}/payments", json={"kind": "DEPOSIT", "amount": "34800"}, headers=h).json()
    assert q["event_id"]
    assert client.delete(f"/api/v1/crm/leads/{lead['id']}", headers=h_admin).status_code == 204

    r = client.post(f"{Q}/{qid}/payments", json={"kind": "SECOND", "amount": "46400"}, headers=h)
    assert r.status_code == 201, r.text
    assert r.json()["paid_total"] == "81200.00"
