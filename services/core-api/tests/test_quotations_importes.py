"""Cotizador · SRS §4 QUOTATIONS NUMERIC(12,2) · un importe que no cabe es 422, no 500 (#14)."""
from tests.test_quotations import Q, _add, setup  # noqa: F401


def test_cantidad_que_desborda_el_total_da_422_y_no_guarda_el_concepto(client, setup):  # noqa: F811
    h, items = setup["h"], setup["items"]
    qid = client.post(Q, json={"lead_id": setup["lead"]["id"]}, headers=h).json()["id"]
    r = _add(client, h, qid, items["REN"], "100000")
    assert r.status_code == 422
    assert client.get(f"{Q}/{qid}", headers=h).json()["items"] == []
    ok = _add(client, h, qid, items["REN"], "1")
    assert ok.status_code == 201
    assert client.patch(f"{Q}/{qid}/items/{ok.json()['items'][0]['id']}", json={"quantity": "100000"}, headers=h).status_code == 422
