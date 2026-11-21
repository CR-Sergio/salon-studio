"""Cotizador · SRS §4 QUOTATIONS + QUOTATION_ITEMS · Operativo §2.2 · DEC P-10, P-13 · aislamiento por tenant."""
from datetime import date, timedelta

import pytest

from app.clock import DEFAULT_TIMEZONE, today_in
from app.models import Tenant, UserRole
from tests.test_leads import NEW_LEAD

Q = "/api/v1/quotations"

def hoy():
    return today_in(DEFAULT_TIMEZONE)  # el hoy del tenant (México), no el del sistema


@pytest.fixture
def setup(client, make_user, db):
    """Tenant con ADMIN y SALES, un recinto, insumos de A06 y un lead de 220 invitados."""
    admin, h_admin = make_user(role=UserRole.ADMIN)
    _, h = make_user(role=UserRole.SALES, tenant=db.get(Tenant, admin.tenant_id))
    loc = client.post("/api/v1/locations", json={"name": "Salón Gran Imperial"}, headers=h_admin).json()
    items = {}
    for sku, cat, name, price, unit in [
        ("REN", "RENTA_RECINTO", "Renta exclusiva", "120000", "POR_EVENTO"),
        ("BAN", "BANQUETE", "Menú Gala 4 tiempos", "650", "POR_PERSONA"),
        ("BEB", "BEBIDAS", "Barra libre premium", "250", "POR_PERSONA"),
        ("MAN", "MANTELERIA_TEXTILES", "Mantel Velvet", "490", "POR_MESA"),
        ("HRS", "LOGISTICA_PERSONAL", "Hora extra de salón", "12500", "POR_HORA"),
    ]:
        items[sku] = client.post("/api/v1/catalog/items", json={"sku": sku, "category": cat, "item_name": name, "unit_price": price, "charge_unit": unit}, headers=h_admin).json()
    lead = client.post("/api/v1/crm/leads", json={**NEW_LEAD, "guest_count": 220, "tentative_date": "2027-03-20", "preferred_location_id": loc["id"]}, headers=h).json()
    return {"h": h, "h_admin": h_admin, "items": items, "lead": lead, "loc": loc}


def _add(client, h, qid, item, qty):
    return client.post(f"{Q}/{qid}/items", json={"catalog_item_id": item["id"], "quantity": qty}, headers=h)


def test_crear_cotizacion_copia_datos_del_lead_y_folio_consecutivo(client, setup):
    h, lead = setup["h"], setup["lead"]
    q = client.post(Q, json={"lead_id": lead["id"]}, headers=h).json()
    assert q["quote_number"] == "COT-0001" and q["status"] == "DRAFT"
    assert (q["event_date"], q["guest_count"], q["location_id"]) == ("2027-03-20", 220, setup["loc"]["id"])
    assert q["valid_until"] == (hoy() + timedelta(days=7)).isoformat()  # Operativo §2.2 "ej. 7 días"
    assert client.post(Q, json={"lead_id": lead["id"]}, headers=h).json()["quote_number"] == "COT-0002"
    assert [x["quote_number"] for x in client.get(f"{Q}?lead_id={lead['id']}", headers=h).json()] == ["COT-0002", "COT-0001"]
    activity = client.get(f"/api/v1/crm/leads/{lead['id']}/activity", headers=h).json()
    assert any(a["description"] == "Creó la cotización COT-0001" for a in activity)


def test_conceptos_del_catalogo_y_calculo_con_reglas(client, setup):
    h, items = setup["h"], setup["items"]
    qid = client.post(Q, json={"lead_id": setup["lead"]["id"]}, headers=h).json()["id"]
    _add(client, h, qid, items["REN"], "1")
    _add(client, h, qid, items["BAN"], "220")
    q = _add(client, h, qid, items["BEB"], "220").json()
    assert q["subtotal"] == "318000.00"  # 120,000 + 143,000 + 55,000
    # P-21: volumen 8% (220 invitados) sobre banquete + bebidas: 15,840; IVA 16% sobre 302,160 = 48,345.60
    assert (q["discount_amount"], q["breakdown"]["discount_source"]) == ("15840.00", "VOLUME")
    assert (q["tax_amount"], q["total"]) == ("48345.60", "350505.60")
    assert [i["line_total"] for i in q["items"]] == ["120000.00", "143000.00", "55000.00"]
    assert sum(float(p["amount"]) for p in q["breakdown"]["payments"]) == pytest.approx(350505.60)

    # cambiar cantidad y quitar concepto
    ban = q["items"][1]["id"]
    assert client.patch(f"{Q}/{qid}/items/{ban}", json={"quantity": "100"}, headers=h).json()["subtotal"] == "240000.00"
    q = client.delete(f"{Q}/{qid}/items/{ban}", headers=h).json()
    assert q["subtotal"] == "175000.00" and q["discount_amount"] == "4400.00"  # queda la barra: 8% de 55,000

    # unidades nuevas: POR_HORA y POR_MESA
    q = _add(client, h, qid, items["HRS"], "2").json()
    q = _add(client, h, qid, items["MAN"], "22").json()
    assert q["subtotal"] == "210780.00"  # 175,000 + 25,000 + 10,780


def test_catalogo_cambia_pero_la_cotizacion_conserva_el_precio(client, setup):
    h, h_admin, items = setup["h"], setup["h_admin"], setup["items"]
    qid = client.post(Q, json={"lead_id": setup["lead"]["id"]}, headers=h).json()["id"]
    _add(client, h, qid, items["REN"], "1")
    client.patch(f"/api/v1/catalog/items/{items['REN']['id']}", json={"unit_price": "150000"}, headers=h_admin)
    assert client.get(f"{Q}/{qid}", headers=h).json()["items"][0]["unit_price"] == "120000.00"
    # archivado o fuera del cotizador: no se puede agregar
    client.patch(f"/api/v1/catalog/items/{items['BEB']['id']}", json={"available_in_quoter": False}, headers=h_admin)
    assert _add(client, h, qid, items["BEB"], "1").status_code == 422
    client.delete(f"/api/v1/catalog/items/{items['BAN']['id']}", headers=h_admin)
    assert _add(client, h, qid, items["BAN"], "1").status_code == 422
    assert _add(client, h, qid, items["MAN"], "0").status_code == 422


def test_reglas_nuevas_se_reflejan_en_el_borrador(client, setup):
    """A07: 'Se sincronizarán las cotizaciones pendientes de firma'."""
    h, h_admin, items = setup["h"], setup["h_admin"], setup["items"]
    qid = client.post(Q, json={"lead_id": setup["lead"]["id"]}, headers=h).json()["id"]
    _add(client, h, qid, items["REN"], "1")
    rules = client.get("/api/v1/business-rules", headers=h_admin).json()
    rules.pop("updated_at")
    client.put("/api/v1/business-rules", json={**rules, "tax_percentage": "0"}, headers=h_admin)
    assert client.get(f"{Q}/{qid}", headers=h).json()["total"] == "120000.00"


def test_recargo_festivo_y_cambio_de_fecha(client, setup):
    h, items = setup["h"], setup["items"]
    qid = client.post(Q, json={"lead_id": setup["lead"]["id"]}, headers=h).json()["id"]
    _add(client, h, qid, items["REN"], "1")
    q = client.patch(f"{Q}/{qid}", json={"event_date": "2027-12-31", "guest_count": 100}, headers=h).json()
    assert q["surcharge_amount"] == "24000.00" and q["breakdown"]["holiday_surcharge"]["applies"] is True  # 20% de la renta
    q = client.patch(f"{Q}/{qid}", json={"event_date": "2027-12-30"}, headers=h).json()
    assert q["surcharge_amount"] == "0.00"


def test_evento_muy_proximo_pagos_vencen_hoy(client, setup):
    """DEC 05/11/2026: si el plazo del 2.º pago o de la liquidación ya pasó al cotizar, vence hoy y se marca."""
    h, items = setup["h"], setup["items"]
    qid = client.post(Q, json={"lead_id": setup["lead"]["id"]}, headers=h).json()["id"]
    _add(client, h, qid, items["REN"], "1")
    soon = (hoy() + timedelta(days=30)).isoformat()  # 2.º pago (90 días antes) ya pasó; liquidación (15) no
    p = client.patch(f"{Q}/{qid}", json={"event_date": soon}, headers=h).json()["breakdown"]["payments"]
    assert (p[1]["due_date"], p[1]["due_adjusted"]) == (hoy().isoformat(), True)
    assert (p[2]["due_date"], p[2]["due_adjusted"]) == ((hoy() + timedelta(days=15)).isoformat(), False)


def test_cupones_en_la_cotizacion(client, setup):
    h, h_admin, items = setup["h"], setup["h_admin"], setup["items"]
    future = (hoy() + timedelta(days=30)).isoformat()
    client.post("/api/v1/coupons", json={"code": "EXPO-GALA", "discount_percentage": "10", "valid_until": future, "max_uses": 1}, headers=h_admin)
    client.post("/api/v1/coupons", json={"code": "VENCIDO", "discount_percentage": "10", "valid_until": "2020-01-01"}, headers=h_admin)
    off = client.post("/api/v1/coupons", json={"code": "APAGADO", "discount_percentage": "10"}, headers=h_admin).json()
    client.patch(f"/api/v1/coupons/{off['id']}", json={"active": False}, headers=h_admin)

    qid = client.post(Q, json={"lead_id": setup["lead"]["id"]}, headers=h).json()["id"]
    _add(client, h, qid, items["REN"], "1")
    _add(client, h, qid, items["BAN"], "220")
    q = client.patch(f"{Q}/{qid}", json={"coupon_code": "expo-gala"}, headers=h).json()
    # cupón 10% de 263,000 = 26,300 > volumen 8% de 143,000 = 11,440 (no hay bebidas) → gana el cupón (P-13)
    assert (q["coupon_code"], q["discount_amount"], q["breakdown"]["discount_source"]) == ("EXPO-GALA", "26300.00", "COUPON")
    for bad in ("VENCIDO", "APAGADO", "NOEXISTE"):
        assert client.patch(f"{Q}/{qid}", json={"coupon_code": bad}, headers=h).status_code == 422, bad
    # max_uses = 1: otra cotización ya no lo puede usar; la misma sí puede reaplicarlo
    other = client.post(Q, json={"lead_id": setup["lead"]["id"]}, headers=h).json()["id"]
    assert client.patch(f"{Q}/{other}", json={"coupon_code": "EXPO-GALA"}, headers=h).status_code == 422
    assert client.patch(f"{Q}/{qid}", json={"coupon_code": "EXPO-GALA"}, headers=h).status_code == 200
    assert client.get("/api/v1/coupons", headers=h).json()[0]["uses"] == 1
    q = client.patch(f"{Q}/{qid}", json={"coupon_code": None}, headers=h).json()
    assert q["coupon_code"] is None and q["breakdown"]["discount_source"] == "VOLUME"


def test_solo_borrador_se_edita(client, setup):
    h, items = setup["h"], setup["items"]
    qid = client.post(Q, json={"lead_id": setup["lead"]["id"]}, headers=h).json()["id"]
    _add(client, h, qid, items["REN"], "1")
    assert client.post(f"{Q}/{qid}/send", headers=h).json()["status"] == "SENT"
    assert _add(client, h, qid, items["REN"], "1").status_code == 409
    assert client.patch(f"{Q}/{qid}", json={"guest_count": 10}, headers=h).status_code == 409
    assert client.post(f"{Q}/{qid}/calculate", headers=h).status_code == 409
    assert client.get(f"{Q}/{qid}", headers=h).status_code == 200


def test_aislamiento_y_lead_archivado(client, setup, make_user):
    h, h_admin, items, lead = setup["h"], setup["h_admin"], setup["items"], setup["lead"]
    _, h_other = make_user(role=UserRole.ADMIN)
    qid = client.post(Q, json={"lead_id": lead["id"]}, headers=h).json()["id"]
    assert client.get(f"{Q}/{qid}", headers=h_other).status_code == 404
    assert client.get(Q, headers=h_other).json() == []
    assert client.post(Q, json={"lead_id": lead["id"]}, headers=h_other).status_code == 404
    assert _add(client, h_other, qid, items["REN"], "1").status_code == 404
    # insumo de otro tenant
    foreign = client.post("/api/v1/catalog/items", json={"sku": "F", "category": "BANQUETE", "item_name": "F", "unit_price": "1", "charge_unit": "POR_EVENTO"}, headers=h_other).json()
    assert _add(client, h, qid, foreign, "1").status_code == 422
    loc_other = client.post("/api/v1/locations", json={"name": "Ajeno"}, headers=h_other).json()
    assert client.patch(f"{Q}/{qid}", json={"location_id": loc_other["id"]}, headers=h).status_code == 422
    client.delete(f"/api/v1/crm/leads/{lead['id']}", headers=h_admin)
    assert client.post(Q, json={"lead_id": lead["id"]}, headers=h).status_code == 409


def test_ningun_hito_vence_antes_de_la_aceptacion(client, setup, monkeypatch):
    """Sprint 10b: evento a 64 días, se envía hoy y se acepta 3 días después. El 2.º pago (90 días antes) ya pasó:
    vence el día de la aceptación y la etiqueta lo dice; la liquidación conserva su fecha."""
    from datetime import datetime, timezone
    from app import clock
    h, items = setup["h"], setup["items"]
    qid = client.post(Q, json={"lead_id": setup["lead"]["id"]}, headers=h).json()["id"]
    _add(client, h, qid, items["REN"], "1")
    event = hoy() + timedelta(days=64)
    loc = client.get("/api/v1/locations", headers=h).json()[0]["id"]
    client.patch(f"{Q}/{qid}", json={"event_date": event.isoformat(), "location_id": loc}, headers=h)
    assert client.post(f"{Q}/{qid}/send", headers=h).status_code == 200
    later = datetime.now(timezone.utc) + timedelta(days=3)
    monkeypatch.setattr(clock, "now_utc", lambda: later)
    accepted_on = hoy()
    p = client.post(f"{Q}/{qid}/accept", headers=h).json()["breakdown"]["payments"]
    assert all(x["due_date"] is None or x["due_date"] >= accepted_on.isoformat() for x in p)
    assert (p[1]["due_date"], p[1]["due_adjusted"], p[1]["due_label"]) == (accepted_on.isoformat(), True, "Vence al aceptar la propuesta")
    assert (p[2]["due_date"], p[2]["due_adjusted"]) == ((event - timedelta(days=15)).isoformat(), False)
    assert client.get(f"{Q}/{qid}", headers=h).json()["breakdown"]["payments"][1]["due_date"] == accepted_on.isoformat()
