"""Reglas de negocio y cupones · SRS §4 BUSINESS_RULES · Operativo §3.1 · DEC P-9, P-11 · permisos Operativo §1.1."""
from datetime import date, timedelta

from app.models import Tenant, UserRole

URL = "/api/v1/business-rules"


def test_valores_iniciales_del_operativo(client, make_user):
    _, h = make_user()
    r = client.get(URL, headers=h).json()
    assert (r["deposit_percentage"], r["second_payment_percentage"], r["final_payment_percentage"]) == ("30.00", "40.00", "30.00")
    assert r["final_payment_days_before"] == 15 and r["quote_validity_days"] == 7 and r["tentative_hold_hours"] == 48
    assert r["guest_tolerance_percentage"] == "5.00" and r["tax_percentage"] == "16.00"
    assert r["cancellation_policy_json"] == [
        {"min_days_before": 91, "refund_percentage": "80"}, {"min_days_before": 30, "refund_percentage": "50"},
        {"min_days_before": 0, "refund_percentage": "0"},
    ]
    assert r["volume_discount_categories"] == ["BANQUETE"]
    assert date.today().replace(month=12, day=25).isoformat() in r["holiday_dates"]


def test_admin_guarda_y_ventas_solo_consulta(client, make_user, db):
    admin, h_admin = make_user(role=UserRole.ADMIN)
    _, h_sales = make_user(role=UserRole.SALES, tenant=db.get(Tenant, admin.tenant_id))
    rules = client.get(URL, headers=h_admin).json()
    rules.pop("updated_at")
    new = {**rules, "deposit_percentage": "50", "second_payment_percentage": "30", "final_payment_percentage": "20",
           "volume_discount_categories": ["BANQUETE", "BEBIDAS"], "holiday_dates": ["2027-12-31"]}
    r = client.put(URL, json=new, headers=h_admin)
    assert r.status_code == 200 and r.json()["deposit_percentage"] == "50.00" and r.json()["holiday_dates"] == ["2027-12-31"]
    assert client.get(URL, headers=h_sales).json()["deposit_percentage"] == "50.00"
    assert client.put(URL, json=new, headers=h_sales).status_code == 403


def test_validaciones_de_reglas(client, make_user):
    _, h = make_user(role=UserRole.ADMIN)
    base = client.get(URL, headers=h).json()
    base.pop("updated_at")
    bad_cases = [
        {"deposit_percentage": "30", "second_payment_percentage": "40", "final_payment_percentage": "20"},  # suma 90
        {"second_payment_days_before": 10, "final_payment_days_before": 15},  # 2.º pago después de la liquidación
        {"cancellation_policy_json": [{"min_days_before": 30, "refund_percentage": 50}]},  # sin tramo desde 0
        {"cancellation_policy_json": [{"min_days_before": 0, "refund_percentage": 0}, {"min_days_before": 0, "refund_percentage": 5}]},
        {"tax_percentage": "101"},
        {"volume_discount_categories": ["FLORES"]},
        {"volume_discount_tiers": [{"min_guests": 0, "discount_percentage": 5}]},
        {"quote_validity_days": 0},
    ]
    for bad in bad_cases:
        assert client.put(URL, json={**base, **bad}, headers=h).status_code == 422, bad


def test_reglas_aisladas_por_tenant(client, make_user):
    _, h_a = make_user(role=UserRole.ADMIN)
    _, h_b = make_user(role=UserRole.ADMIN)
    rules = client.get(URL, headers=h_a).json()
    rules.pop("updated_at")
    client.put(URL, json={**rules, "tax_percentage": "8"}, headers=h_a)
    assert client.get(URL, headers=h_b).json()["tax_percentage"] == "16.00"


def test_cupones(client, make_user, db):
    admin, h = make_user(role=UserRole.ADMIN)
    _, h_sales = make_user(role=UserRole.SALES, tenant=db.get(Tenant, admin.tenant_id))
    _, h_other = make_user(role=UserRole.ADMIN)
    c = client.post("/api/v1/coupons", json={"code": "boda-otono26", "discount_percentage": "10",
                                             "valid_until": (date.today() + timedelta(days=30)).isoformat(), "max_uses": 15}, headers=h)
    assert c.status_code == 201 and c.json()["code"] == "BODA-OTONO26" and c.json()["uses"] == 0
    assert client.post("/api/v1/coupons", json={"code": "BODA-OTONO26", "discount_percentage": "5"}, headers=h).status_code == 409
    assert client.post("/api/v1/coupons", json={"code": "con espacio", "discount_percentage": "5"}, headers=h).status_code == 422
    assert client.post("/api/v1/coupons", json={"code": "X1Y", "discount_percentage": "5"}, headers=h_sales).status_code == 403
    cid = c.json()["id"]
    assert client.patch(f"/api/v1/coupons/{cid}", json={"active": False}, headers=h).json()["active"] is False
    assert client.patch(f"/api/v1/coupons/{cid}", json={"active": False}, headers=h_other).status_code == 404
    assert [x["code"] for x in client.get("/api/v1/coupons", headers=h_sales).json()] == ["BODA-OTONO26"]
    assert client.get("/api/v1/coupons", headers=h_other).json() == []
