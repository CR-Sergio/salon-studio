"""Cotizador · Operativo §2.2 · DEC P-9/P-13: al enviar no se congela un cupón que dejó de ser válido."""
from datetime import timedelta

import pytest

from tests.test_quotations import Q, _add, hoy, setup  # noqa: F401


def _draft_with_coupon(client, setup, **coupon):
    h, h_admin, items = setup["h"], setup["h_admin"], setup["items"]
    created = client.post("/api/v1/coupons", json={"code": "MEDIO", "discount_percentage": "50", **coupon}, headers=h_admin).json()
    qid = client.post(Q, json={"lead_id": setup["lead"]["id"]}, headers=h).json()["id"]
    _add(client, h, qid, items["REN"], "1")
    assert client.patch(f"{Q}/{qid}", json={"coupon_code": "MEDIO"}, headers=h).status_code == 200
    return qid, created["id"]


@pytest.mark.parametrize("change", [{"active": False}, {"valid_until": "2026-01-01"}])
def test_enviar_rechaza_cupon_desactivado_o_vencido(client, setup, change):
    h, h_admin = setup["h"], setup["h_admin"]
    qid, coupon_id = _draft_with_coupon(client, setup, valid_until=(hoy() + timedelta(days=30)).isoformat())
    client.patch(f"/api/v1/coupons/{coupon_id}", json=change, headers=h_admin)
    sent = client.post(f"{Q}/{qid}/send", headers=h)
    assert sent.status_code == 422, sent.text
    assert client.get(f"{Q}/{qid}", headers=h).json()["status"] == "DRAFT"
