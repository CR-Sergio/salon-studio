"""Fix #11: una propuesta vencida deja de verse SENT en la lista, libera su cupón y no se manda por WhatsApp (Operativo §2.2)."""
import uuid
from datetime import timedelta

from app.models import Quotation
from tests.test_commercial_flow import Q, env, hoy  # noqa: F401  (fixture)
from tests.test_sprint10 import _sent_quotation, tool
from tests.test_sprint10 import env as env10  # noqa: F401  (fixture)


def _vencer(db, quotation_id):
    row = db.get(Quotation, uuid.UUID(quotation_id))
    row.valid_until = hoy() - timedelta(days=1)
    db.commit()


def test_la_lista_muestra_vencida_la_propuesta_fuera_de_vigencia(client, env, db):
    _, q = env["quotation"]()
    _vencer(db, q["id"])
    listed = client.get(Q, headers=env["h"]).json()
    assert [x["status"] for x in listed if x["id"] == q["id"]] == ["EXPIRED"]


def test_el_cupon_de_una_propuesta_vencida_queda_libre(client, env, db):
    h = env["h"]
    coupon = client.post("/api/v1/coupons", json={"code": "UNICO", "discount_percentage": "10", "max_uses": 1}, headers=env["h_admin"]).json()
    _, first = env["quotation"]("Ana", send=False)
    assert client.patch(f"{Q}/{first['id']}", json={"coupon_code": "UNICO"}, headers=h).status_code == 200
    assert client.post(f"{Q}/{first['id']}/send", headers=h).status_code == 200
    _, second = env["quotation"]("Bea", day=(hoy() + timedelta(days=201)).isoformat(), send=False)
    _vencer(db, first["id"])
    uses = [c["uses"] for c in client.get("/api/v1/coupons", headers=h).json() if c["id"] == coupon["id"]]
    assert uses == [0]
    assert client.patch(f"{Q}/{second['id']}", json={"coupon_code": "UNICO"}, headers=h).status_code == 200


def test_una_propuesta_vencida_no_se_manda_por_whatsapp_ni_por_el_bot(client, env10, db):
    lead, q = _sent_quotation(client, env10)
    _vencer(db, q["id"])
    assert client.post(f"/api/v1/whatsapp/quotations/{q['id']}/send", headers=env10["h"]).status_code == 409
    assert tool(client, "send-quotation", env10["tid"], lead_id=lead["lead_id"]).json()["ok"] is False
