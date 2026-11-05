"""Recintos · SRS §4 LOCATIONS (geo_coordinates PostGIS) · DEC P-2."""
from sqlalchemy import text

from app.db import engine
from app.models import Tenant, UserRole

URL = "/api/v1/locations"
SALON = {"name": "Salón Gran Imperial", "address": "Av. Constitución 100, Monterrey", "lat": 25.6714, "lng": -100.3093}


def test_alta_con_coordenadas_postgis(client, make_user):
    _, h = make_user(role=UserRole.ADMIN)
    loc = client.post(URL, json=SALON, headers=h).json()
    assert (loc["lat"], loc["lng"]) == (SALON["lat"], SALON["lng"])
    with engine.connect() as conn:
        wkt = conn.execute(text("SELECT ST_AsText(geo_coordinates) FROM locations WHERE id = :i"), {"i": loc["id"]}).scalar()
    assert wkt == "POINT(-100.3093 25.6714)"  # PostGIS guarda (lng lat)


def test_editar_y_quitar_coordenadas(client, make_user):
    _, h = make_user(role=UserRole.ADMIN)
    loc = client.post(URL, json={"name": "Jardín"}, headers=h).json()
    assert loc["lat"] is None
    r = client.patch(f"{URL}/{loc['id']}", json={"lat": 19.4326, "lng": -99.1332, "address": "CDMX"}, headers=h).json()
    assert (r["lat"], r["lng"], r["address"], r["name"]) == (19.4326, -99.1332, "CDMX", "Jardín")
    assert client.patch(f"{URL}/{loc['id']}", json={"lat": None, "lng": None}, headers=h).json()["lat"] is None


def test_aforos_y_medidas(client, make_user):
    """DEC: aforo de banquete y de cóctel, superficie, largo y ancho (Operativo §1.1, §2.4, §3.1; A09)."""
    _, h = make_user(role=UserRole.ADMIN)
    m = {"banquet_capacity": 500, "cocktail_capacity": 650, "area_m2": "540.00", "length_m": "30.00", "width_m": "18.00"}
    loc = client.post(URL, json={**SALON, **m}, headers=h).json()
    assert {k: loc[k] for k in m} == m
    r = client.patch(f"{URL}/{loc['id']}", json={"banquet_capacity": 480, "width_m": None}, headers=h).json()
    assert (r["banquet_capacity"], r["width_m"], r["cocktail_capacity"]) == (480, None, 650)
    for bad in ({"banquet_capacity": -1}, {"area_m2": "-5"}, {"length_m": "1.234"}, {"cocktail_capacity": 2**31}):
        assert client.post(URL, json={**SALON, **bad}, headers=h).status_code == 422, bad


def test_validaciones(client, make_user):
    _, h = make_user(role=UserRole.ADMIN)
    assert client.post(URL, json={**SALON, "lat": 91}, headers=h).status_code == 422
    assert client.post(URL, json={**SALON, "lng": -181}, headers=h).status_code == 422
    assert client.post(URL, json={"name": "X", "lat": 20}, headers=h).status_code == 422  # lat sin lng
    assert client.post(URL, json={"name": ""}, headers=h).status_code == 422


def test_permisos_y_aislamiento(client, make_user, db):
    admin, h_admin = make_user(role=UserRole.ADMIN)
    _, h_sales = make_user(role=UserRole.SALES, tenant=db.get(Tenant, admin.tenant_id))
    _, h_other = make_user(role=UserRole.ADMIN)
    loc = client.post(URL, json=SALON, headers=h_admin).json()
    assert [x["id"] for x in client.get(URL, headers=h_sales).json()] == [loc["id"]]
    assert client.post(URL, json=SALON, headers=h_sales).status_code == 403
    assert client.patch(f"{URL}/{loc['id']}", json={"name": "Y"}, headers=h_sales).status_code == 403
    assert client.get(URL, headers=h_other).json() == []
    assert client.get(f"{URL}/{loc['id']}", headers=h_other).status_code == 404
    assert client.patch(f"{URL}/{loc['id']}", json={"name": "Y"}, headers=h_other).status_code == 404
