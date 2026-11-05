"""Catálogo · SRS §4 DECORATION_CATALOG + DEC P-7/P-8 · permisos Operativo §1.1 · aislamiento por tenant."""
from app.models import Tenant, UserRole

ITEM = {"category": "SILLERIA_MOBILIARIO", "item_name": "Silla Crossback roble envejecido", "unit_price": "185.00",
        "sku": "INS-SIL-042", "charge_unit": "POR_PIEZA", "texture_sample_url": "https://cdn.example/silla.jpg"}
URL = "/api/v1/catalog/items"


def test_admin_da_de_alta_edita_y_archiva(client, make_user):
    _, h = make_user(role=UserRole.ADMIN)
    item = client.post(URL, json=ITEM, headers=h).json()
    assert item["available_in_quoter"] is True and item["unit_price"] == "185.00" and item["archived_at"] is None
    r = client.patch(f"{URL}/{item['id']}", json={"unit_price": "199.50", "available_in_quoter": False}, headers=h)
    assert r.status_code == 200 and r.json()["unit_price"] == "199.50" and r.json()["available_in_quoter"] is False
    # DEC: borrar = archivar
    assert client.delete(f"{URL}/{item['id']}", headers=h).status_code == 204
    assert client.delete(f"{URL}/{item['id']}", headers=h).status_code == 204  # idempotente
    assert client.get(URL, headers=h).json() == []  # fuera del catálogo
    assert client.get(f"{URL}/{item['id']}", headers=h).json()["archived_at"] is not None  # se sigue consultando
    assert client.patch(f"{URL}/{item['id']}", json={"unit_price": "1"}, headers=h).status_code == 409
    # su SKU queda libre para un insumo nuevo
    assert client.post(URL, json=ITEM, headers=h).status_code == 201


def test_seis_unidades_de_cobro(client, make_user):
    """DEC: POR_EVENTO, POR_PERSONA, POR_PIEZA, POR_SERVICIO + POR_HORA (Operativo §3.1) y POR_MESA (A06/A08)."""
    _, h = make_user(role=UserRole.ADMIN)
    for i, unit in enumerate(("POR_EVENTO", "POR_PERSONA", "POR_PIEZA", "POR_SERVICIO", "POR_HORA", "POR_MESA")):
        assert client.post(URL, json={**ITEM, "sku": f"U-{i}", "charge_unit": unit}, headers=h).status_code == 201


def test_ventas_consulta_pero_no_edita(client, make_user, db):
    admin, h_admin = make_user(role=UserRole.ADMIN)
    _, h_sales = make_user(role=UserRole.SALES, tenant=db.get(Tenant, admin.tenant_id))
    item = client.post(URL, json=ITEM, headers=h_admin).json()
    assert client.get(URL, headers=h_sales).status_code == 200
    assert client.post(URL, json={**ITEM, "sku": "X"}, headers=h_sales).status_code == 403
    assert client.patch(f"{URL}/{item['id']}", json={"unit_price": "1"}, headers=h_sales).status_code == 403
    assert client.delete(f"{URL}/{item['id']}", headers=h_sales).status_code == 403


def test_validaciones(client, make_user):
    _, h = make_user(role=UserRole.ADMIN)
    for bad in ({**ITEM, "category": "MANTELES"}, {**ITEM, "charge_unit": "POR_KILO"}, {**ITEM, "unit_price": "-1"},
                {**ITEM, "unit_price": "1.234"}, {**ITEM, "texture_sample_url": "javascript:alert(1)"}, {**ITEM, "sku": ""}):
        assert client.post(URL, json=bad, headers=h).status_code == 422, bad
    item = client.post(URL, json=ITEM, headers=h).json()
    assert client.patch(f"{URL}/{item['id']}", json={"item_name": None}, headers=h).status_code == 422


def test_sku_unico_por_tenant(client, make_user):
    _, h_a = make_user(role=UserRole.ADMIN)
    _, h_b = make_user(role=UserRole.ADMIN)
    assert client.post(URL, json=ITEM, headers=h_a).status_code == 201
    assert client.post(URL, json=ITEM, headers=h_a).status_code == 409
    assert client.post(URL, json=ITEM, headers=h_b).status_code == 201  # otro tenant: mismo SKU sí


def test_filtros_y_aislamiento(client, make_user):
    _, h_a = make_user(role=UserRole.ADMIN)
    _, h_b = make_user(role=UserRole.ADMIN)
    client.post(URL, json=ITEM, headers=h_a)
    client.post(URL, json={**ITEM, "sku": "BAN-01", "item_name": "Menú Gala 4 tiempos", "category": "BANQUETE",
                           "charge_unit": "POR_PERSONA", "available_in_quoter": False}, headers=h_a)
    assert [i["sku"] for i in client.get(f"{URL}?category=BANQUETE", headers=h_a).json()] == ["BAN-01"]
    assert [i["sku"] for i in client.get(f"{URL}?available_in_quoter=true", headers=h_a).json()] == ["INS-SIL-042"]
    assert [i["sku"] for i in client.get(f"{URL}?q=gala", headers=h_a).json()] == ["BAN-01"]
    item_a = client.get(URL, headers=h_a).json()[0]
    assert client.get(URL, headers=h_b).json() == []
    assert client.get(f"{URL}/{item_a['id']}", headers=h_b).status_code == 404
    assert client.patch(f"{URL}/{item_a['id']}", json={"unit_price": "1"}, headers=h_b).status_code == 404
    assert client.delete(f"{URL}/{item_a['id']}", headers=h_b).status_code == 404
