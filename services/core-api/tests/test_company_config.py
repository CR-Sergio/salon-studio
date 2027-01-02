"""Personalización por empresa · DEC 23/12/2026."""
import io
import json
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from PIL import Image
from sqlalchemy import select

from app import ai, clock, modules
from app.branding import DEFAULT_PALETTE, contrast, palette
from app.models import Coupon, DateHold, DecorationCatalog, EventType, HoldStatus, Lead, LeadSource, Quotation, QuotationStatus, Tenant, TenantSettings, User, UserRole
from app.routers.bot_tools import _offered
from app.routers.whatsapp import knowledge_docs
from app.security import create_token, hash_password
from app.tenant_settings import event_type_in, settings_of

P = "/api/v1/platform"


@pytest.fixture
def owner(db):
    u = User(tenant_id=None, email="duenio@plataforma.example", full_name="Dueño", role=UserRole.PLATFORM_OWNER, password_hash=hash_password("x" * 10), totp_enabled=True)
    db.add(u)
    db.commit()
    return {"Authorization": f"Bearer {create_token(u, mfa=True)}"}


@pytest.fixture
def company(client, owner):
    def _new(name="Hacienda Nueva", **extra):
        r = client.post(f"{P}/tenants", headers=owner, json={
            "name": name, "admin": {"email": f"{uuid.uuid4().hex[:8]}@empresa.example", "full_name": "Gerente", "password": "segura1234"}, **extra})
        assert r.status_code == 201, r.text
        return r.json()["id"]

    return _new


def _png(size=(900, 300), fmt="PNG"):
    buf = io.BytesIO()
    Image.new("RGB", size, "#204060").save(buf, fmt)
    return buf.getvalue()


def _config(client, owner, tid):
    r = client.get(f"{P}/tenants/{tid}/config", headers=owner)
    assert r.status_code == 200, r.text
    return r.json()


def _check(config, section):
    return next(c for c in config["checklist"] if c["section"] == section)


@pytest.mark.parametrize("primary", ["#FFFF00", "#D32F2F", "#FFFFFF", "#000000", "#FF69B4", "#00FFCC", "#7F7F7F", "#1F5C99"])
@pytest.mark.parametrize("dark", [None, "#B71C1C", "#FFFFFF", "#000000", "#88CC44"])
def test_cualquier_color_de_marca_da_textos_legibles(primary, dark):
    p = palette(primary, dark)
    assert contrast(p["primary"], "#FFFFFF") >= 4.5  # texto blanco del botón
    assert contrast(p["dark"], "#FFFFFF") >= 9  # menú lateral, con texto blanco al 70 %
    assert contrast(p["soft"], p["dark"]) >= 4.5  # opción activa del menú
    assert contrast(p["ink"], p["soft"]) >= 4.5  # etiquetas
    assert contrast(p["primary"], "#E8E8E5") >= 4.5  # importes sobre gris
    assert contrast(p["soft"], "#FFFFFF") >= 1.4  # fecha apartada en el calendario


def test_sin_personalizar_se_ve_igual_que_antes(client, make_user):
    _, h = make_user(role=UserRole.ADMIN)
    plan = client.get("/api/v1/me", headers=h).json()["tenant"]
    assert plan["brand"]["palette"] == DEFAULT_PALETTE and plan["brand"]["logo_url"] is None
    assert [t["label"] for t in plan["event_types"]] == ["Boda", "XV Años", "Corporativo", "Aniversario", "Otro"]
    assert plan["stage_labels"]["WON"] == "Ganado"


def test_solo_el_dueno_de_la_plataforma_con_dos_pasos(client, make_user, db, owner):
    admin, h = make_user(role=UserRole.ADMIN)
    platform = db.scalar(select(User).where(User.role == UserRole.PLATFORM_OWNER))
    sin_codigo = {"Authorization": f"Bearer {create_token(platform)}"}
    tid = admin.tenant_id
    for headers in (h, sin_codigo):
        assert client.get(f"{P}/company-templates", headers=headers).status_code == 403
        assert client.get(f"{P}/tenants/{tid}/config", headers=headers).status_code == 403
        assert client.patch(f"{P}/tenants/{tid}/config", json={"brand": {"tagline": "x"}}, headers=headers).status_code == 403
        assert client.post(f"{P}/tenants/{tid}/config/apply", json={"template": "CORPORATIVO"}, headers=headers).status_code == 403
        assert client.put(f"{P}/tenants/{tid}/logo", files={"file": ("l.png", _png())}, headers=headers).status_code == 403
        assert client.delete(f"{P}/tenants/{tid}/logo", headers=headers).status_code == 403


def test_la_empresa_nueva_arranca_con_la_plantilla_de_su_giro(client, owner, company):
    tid = company(template="CORPORATIVO")
    c = _config(client, owner, tid)
    types = {t["code"]: t for t in c["crm"]["event_types"]}
    assert not types["BODA"]["active"] and types["CORPORATIVO"]["label"] == "Congreso o convención"
    assert c["crm"]["stage_labels"]["WON"] == "Contratado" and c["rules"]["second_payment_days_before"] == 45
    assert c["tenant"]["modules"] == ["CORE", "WHATSAPP_COMERCIAL"] and c["brand"]["primary_color"] == "#1F5C99"
    # ningún precio inventado puede llegar a una cotización
    assert c["catalog"] and all(i["unit_price"] == "0.00" and not i["available_in_quoter"] for i in c["catalog"])
    assert not _check(c, "catalog")["done"] and _check(c, "users")["done"]


def test_la_lista_distingue_lo_de_la_plantilla_de_lo_revisado(client, owner, company):
    tid = company(template="CORPORATIVO")
    check = {c["section"]: c for c in _config(client, owner, tid)["checklist"]}
    assert not check["brand"]["done"], "los colores de la plantilla no son la marca de la empresa"
    assert check["crm"]["done"] and not check["crm"]["reviewed"]
    saved = client.patch(f"{P}/tenants/{tid}/config", headers=owner,
                         json={"brand": {"primary_color": "#0A7D5A"}, "crm": {"stage_labels": {"NEW": "Prospecto"}}}).json()
    check = {c["section"]: c for c in saved["checklist"]}
    assert check["brand"]["done"] and check["crm"]["reviewed"] and not check["plan"]["reviewed"]


def test_plantilla_desconocida_no_deja_una_empresa_a_medias(client, owner, db):
    r = client.post(f"{P}/tenants", headers=owner, json={"name": "Rota", "template": "NO_EXISTE",
                                                       "admin": {"email": "a@rota.example", "full_name": "A", "password": "segura1234"}})
    assert r.status_code == 404 and db.scalar(select(Tenant).where(Tenant.name == "Rota")) is None


def test_un_solo_guardado_cambia_todo_y_el_salon_lo_ve(client, owner, company):
    tid = company(template="BODAS_GALAS")
    c = _config(client, owner, tid)
    banquet = next(i for i in c["catalog"] if i["sku"] == "BAN-001")
    rules = {k: v for k, v in c["rules"].items() if k != "updated_at"} | {"deposit_percentage": "50", "second_payment_percentage": "20"}
    r = client.patch(f"{P}/tenants/{tid}/config", headers=owner, json={
        "company": {"contact_phone": "55 1234 5678", "website": "quintareal.example"},
        "brand": {"brand_name": "Quinta Real", "tagline": "Eventos", "primary_color": "#0A7D5A", "proposal_note": "Gracias por elegirnos"},
        "crm": {"event_types": [{"code": "XV_ANOS", "label": "Quinceañera", "active": True}], "stage_labels": {"APPOINTMENT": "Recorrido"}},
        "rules": rules, "plan": {"modules": {"WHATSAPP_COMERCIAL": False, "WHATSAPP_INVITADOS": False, "AMBIENTACION_IA": False}, "max_users": 3},
        "locations": [{"name": "Patio", "banquet_capacity": 200}],
        "catalog": [{**banquet, "unit_price": "850", "available_in_quoter": True}],
        "users": [{"full_name": "Vendedora", "email": "Ventas@Quinta.example", "role": "SALES", "password": "ventas12345"}]})
    assert r.status_code == 200, r.text
    c = r.json()
    assert c["last_change"]["user"] == "Dueño" and {x["section"] for x in c["checklist"] if not x["done"]} == {"locations"}  # #114: faltan las medidas del recinto para el croquis
    login = client.post("/api/v1/auth/login", json={"email": "ventas@quinta.example", "password": "ventas12345"}, headers={"X-Client-Type": "native"})
    h = {"Authorization": f"Bearer {login.json()['access_token']}"}
    plan = client.get("/api/v1/me", headers=h).json()["tenant"]
    assert plan["brand"]["name"] == "Quinta Real" and plan["brand"]["website"] == "https://quintareal.example" and plan["modules"] == ["CORE", "CROQUIS_2D", "CHECKIN_QR"]
    assert plan["stage_labels"]["APPOINTMENT"] == "Recorrido" and plan["stage_labels"]["NEW"] == "Nuevo"
    assert next(t for t in plan["event_types"] if t["code"] == "XV_ANOS")["label"] == "Quinceañera"
    assert client.get("/api/v1/business-rules", headers=h).json()["deposit_percentage"] == "50.00"
    assert [x["name"] for x in client.get("/api/v1/locations", headers=h).json()] == ["Patio"]
    quotable = client.get("/api/v1/catalog/items?available_in_quoter=true", headers=h).json()
    assert [(i["sku"], i["unit_price"]) for i in quotable] == [("BAN-001", "850.00")]


def test_si_una_seccion_falla_no_se_guarda_ninguna(client, owner, company):
    tid = company(max_locations=1)
    before = _config(client, owner, tid)
    r = client.patch(f"{P}/tenants/{tid}/config", headers=owner, json={
        "brand": {"tagline": "No debe quedar"}, "crm": {"stage_labels": {"NEW": "Tampoco"}}, "plan": {"modules": {"CROQUIS_2D": True}},
        "locations": [{"name": "Uno"}, {"name": "Dos"}]})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "LIMIT_REACHED"
    assert _config(client, owner, tid) == before


def test_un_id_de_otra_empresa_no_se_toca(client, owner, company):
    a, b = company("A", template="BODAS_GALAS"), company("B", template="BODAS_GALAS")
    client.patch(f"{P}/tenants/{a}/config", headers=owner, json={"locations": [{"name": "De A"}]})
    ca, before = _config(client, owner, a), _config(client, owner, b)
    user = {**ca["users"][0], "full_name": "Robado"}
    for body in ({"locations": [{"id": ca["locations"][0]["id"], "name": "X"}]}, {"catalog": [{**ca["catalog"][0], "item_name": "X"}]}, {"users": [user]}):
        assert client.patch(f"{P}/tenants/{b}/config", headers=owner, json=body).status_code == 404
    assert _config(client, owner, a) == ca and _config(client, owner, b) == before


def test_el_anfitrion_no_se_edita_ni_se_ve_como_personal(client, owner, company, make_user, db):
    tid = company()
    host, _ = make_user(role=UserRole.HOST, tenant=db.get(Tenant, uuid.UUID(tid)))
    assert str(host.id) not in {u["id"] for u in _config(client, owner, tid)["users"]}
    r = client.patch(f"{P}/tenants/{tid}/config", headers=owner,
                     json={"users": [{"id": str(host.id), "full_name": "X", "email": host.email, "role": "ADMIN"}]})
    assert r.status_code == 404


def test_copiar_otra_empresa_trae_su_forma_de_trabajar_sin_lo_suyo(client, owner, company, db):
    a, b = company("Origen", template="CORPORATIVO"), company("Destino")
    ca = _config(client, owner, a)
    client.put(f"{P}/tenants/{a}/logo", files={"file": ("l.png", _png())}, headers=owner)
    rules = {k: v for k, v in ca["rules"].items() if k != "updated_at"} | {"tax_percentage": "8", "extra_guest_price": "777"}
    client.patch(f"{P}/tenants/{a}/config", headers=owner, json={
        "company": {"contact_phone": "5500000000"}, "rules": rules, "catalog": [{**ca["catalog"][0], "unit_price": "999", "available_in_quoter": True}]})
    db.add(Coupon(tenant_id=uuid.UUID(a), code="SECRETO", discount_percentage=10))
    db.commit()
    r = client.post(f"{P}/tenants/{b}/config/apply", json={"from_tenant_id": a}, headers=owner)
    assert r.status_code == 200, r.text
    cb = r.json()
    assert cb["crm"] == ca["crm"] and cb["rules"]["tax_percentage"] == "8.00" and cb["rules"]["extra_guest_price"] == "1150.00"
    assert {i["sku"] for i in cb["catalog"]} == {i["sku"] for i in ca["catalog"]} and all(i["unit_price"] == "0.00" for i in cb["catalog"])
    assert cb["brand"]["logo_url"] is None and cb["company"]["contact_phone"] is None and cb["company"]["name"] == "Destino"
    assert not db.scalar(select(Coupon).where(Coupon.tenant_id == uuid.UUID(b)))


def test_aplicar_una_plantilla_no_pisa_los_precios_ya_capturados(client, owner, company):
    tid = company(template="BODAS_GALAS")
    item = next(i for i in _config(client, owner, tid)["catalog"] if i["sku"] == "BAN-001")
    client.patch(f"{P}/tenants/{tid}/config", headers=owner, json={"catalog": [{**item, "unit_price": "700", "available_in_quoter": True}]})
    c = client.post(f"{P}/tenants/{tid}/config/apply", json={"template": "JARDIN_HACIENDA"}, headers=owner).json()
    assert next(i for i in c["catalog"] if i["sku"] == "BAN-001")["unit_price"] == "700.00" and any(i["item_name"] == "Carpa" for i in c["catalog"])


def test_logo_valida_se_sirve_sin_sesion_y_se_quita(client, owner, company):
    tid = company()
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    for bad in (svg, b"no es imagen", _png(fmt="GIF")):
        assert client.put(f"{P}/tenants/{tid}/logo", files={"file": ("l.png", bad)}, headers=owner).status_code == 422
    url = client.put(f"{P}/tenants/{tid}/logo", files={"file": ("l.jpg", _png(fmt="JPEG"))}, headers=owner).json()["brand"]["logo_url"]
    r = client.get(url)
    assert r.status_code == 200 and r.headers["content-type"] == "image/png" and Image.open(io.BytesIO(r.content)).size == (480, 160)
    assert client.get(url[:-4] + "0000").status_code == 404
    client.delete(f"{P}/tenants/{tid}/logo", headers=owner)
    assert client.get(url).status_code == 404


def test_usuarios_contrasena_sesion_y_gerencia_obligatoria(client, owner, company):
    tid = company()
    u = _config(client, owner, tid)["users"][0]
    login = lambda pw: client.post("/api/v1/auth/login", json={"email": u["email"], "password": pw}, headers={"X-Client-Type": "native"})
    h = {"Authorization": f"Bearer {login('segura1234').json()['access_token']}"}
    assert client.patch(f"{P}/tenants/{tid}/config", headers=owner, json={"users": [{**u, "role": "SALES"}]}).status_code == 422
    assert client.get("/api/v1/me", headers=h).status_code == 200  # nada cambió
    assert client.patch(f"{P}/tenants/{tid}/config", headers=owner, json={"users": [{**u, "full_name": "Otro nombre"}]}).status_code == 200
    assert client.get("/api/v1/me", headers=h).json()["full_name"] == "Otro nombre"
    assert client.patch(f"{P}/tenants/{tid}/config", headers=owner, json={"users": [{**u, "password": "nueva12345"}]}).status_code == 200
    assert client.get("/api/v1/me", headers=h).status_code == 401 and login("segura1234").status_code == 401 and login("nueva12345").status_code == 200
    for role in ("HOST", "PLATFORM_OWNER"):
        assert client.patch(f"{P}/tenants/{tid}/config", headers=owner, json={"users": [{**u, "role": role}]}).status_code == 422
    dup = {"full_name": "Doble", "email": u["email"], "role": "SALES", "password": "ventas12345"}
    assert client.patch(f"{P}/tenants/{tid}/config", headers=owner, json={"users": [dup]}).json()["detail"] == "Ya existe un usuario con ese correo"


def test_validaciones_del_formulario(client, owner, company):
    tid = company(template="BODAS_GALAS")
    item = _config(client, owner, tid)["catalog"][0]
    for body in ({"brand": {"primary_color": "rojo"}}, {"company": {"name": ""}}, {"company": {"timezone": "Marte/Olympus"}},
                 {"crm": {"stage_labels": {"NEW": "Ganado"}}}, {"crm": {"stage_labels": {"INVENTADA": "X"}}}, {"desconocida": {}}):
        assert client.patch(f"{P}/tenants/{tid}/config", headers=owner, json=body).status_code == 422, body
    new = {"category": "BANQUETE", "item_name": "Repetido", "sku": item["sku"], "charge_unit": "POR_PIEZA", "unit_price": "1"}
    assert client.patch(f"{P}/tenants/{tid}/config", headers=owner, json={"catalog": [new]}).json()["detail"] == "Ya existe un concepto con ese SKU"
    c = client.patch(f"{P}/tenants/{tid}/config", headers=owner, json={"catalog": [{**item, "archived": True}, new]})
    assert c.status_code == 200, c.text  # archivar libera el SKU en el mismo guardado


def test_otro_siempre_queda_activo(client, owner, company):
    tid = company()
    c = client.patch(f"{P}/tenants/{tid}/config", headers=owner, json={"crm": {"event_types": [{"code": "OTRO", "label": "Otro", "active": False}]}}).json()
    assert next(t for t in c["crm"]["event_types"] if t["code"] == "OTRO")["active"]


def test_la_marca_llega_al_pdf(client, owner, company, monkeypatch, db):
    from app import pdf

    html = []
    monkeypatch.setattr("app.routers.quotations.to_pdf", lambda h: html.append(h) or b"%PDF", raising=False)
    monkeypatch.setattr(pdf, "to_pdf", lambda h: html.append(h) or b"%PDF")
    tid = company(template="CORPORATIVO")
    client.put(f"{P}/tenants/{tid}/logo", files={"file": ("l.png", _png())}, headers=owner)
    client.patch(f"{P}/tenants/{tid}/config", headers=owner, json={"brand": {"proposal_note": "Nota <b>propia</b>"}, "company": {"contact_phone": "5512345678"}})
    admin = db.scalar(select(User).where(User.tenant_id == uuid.UUID(tid)))
    h = {"Authorization": f"Bearer {create_token(admin)}"}
    lead = client.post("/api/v1/crm/leads", headers=h, json={"first_name": "Ana", "phone": "8112345678", "event_type": "CORPORATIVO"}).json()
    q = client.post("/api/v1/quotations", headers=h, json={"lead_id": lead["id"]}).json()
    assert client.get(f"/api/v1/quotations/{q['id']}/pdf", headers=h).status_code == 200
    for expected in ("Congreso o convención", "data:image/png;base64,", "Nota &lt;b&gt;propia", "5512345678", "#14202E"):
        assert expected in html[0]


def test_borrar_la_empresa_borra_su_personalizacion(db, client, owner, company):
    tid = uuid.UUID(company(template="BODAS_GALAS"))
    assert db.get(TenantSettings, tid)
    db.execute(Tenant.__table__.delete().where(Tenant.id == tid))
    db.commit()
    db.expire_all()
    assert db.get(TenantSettings, tid) is None and not db.scalar(select(DecorationCatalog).where(DecorationCatalog.tenant_id == tid))


def test_la_vista_previa_usa_la_misma_paleta_que_se_guarda(client, owner, company):
    tid = company()
    colors = {"primary": "#FFEE00", "dark": "#88CC44"}
    preview = client.get(f"{P}/palette", params=colors, headers=owner).json()
    saved = client.patch(f"{P}/tenants/{tid}/config", headers=owner, json={"brand": {"primary_color": "#FFEE00", "dark_color": "#88CC44"}}).json()
    assert preview == saved["brand"]["palette"]
    assert client.get(f"{P}/palette", params={"primary": "rojo", "dark": "#000000"}, headers=owner).status_code == 422


def test_la_propuesta_en_linea_lleva_la_marca_de_su_empresa(client, owner, company):
    from app import proposals

    tid = company(template="BODAS_GALAS")
    item = _config(client, owner, tid)["catalog"][0]
    r = client.patch(f"{P}/tenants/{tid}/config", headers=owner, json={
        "brand": {"brand_name": "Los Olivos", "primary_color": "#0A7D5A", "proposal_note": "Gracias"}, "company": {"contact_phone": "5512345678"},
        "crm": {"event_types": [{"code": "XV_ANOS", "label": "Quinceañera", "active": True}]}, "locations": [{"name": "Patio", "banquet_capacity": 200}],
        "catalog": [{**item, "unit_price": "850", "available_in_quoter": True}],
        "users": [{"full_name": "Vendedora", "email": "v@olivos.example", "role": "SALES", "password": "ventas12345"}]})
    assert r.status_code == 200, r.text
    token = client.post("/api/v1/auth/login", json={"email": "v@olivos.example", "password": "ventas12345"}, headers={"X-Client-Type": "native"}).json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    date = (clock.now_utc().date() + timedelta(days=200)).isoformat()
    lead = client.post("/api/v1/crm/leads", headers=h, json={"first_name": "Regina", "phone": "5512345670", "event_type": "XV_ANOS", "guest_count": 100,
                                                             "tentative_date": date, "preferred_location_id": r.json()["locations"][0]["id"]}).json()
    q = client.post("/api/v1/quotations", headers=h, json={"lead_id": lead["id"]}).json()
    assert client.post(f"/api/v1/quotations/{q['id']}/items", headers=h, json={"catalog_item_id": item["id"], "quantity": "1"}).status_code < 300
    sent = client.post(f"/api/v1/quotations/{q['id']}/send", headers=h)
    assert sent.status_code == 200, sent.text
    client.cookies.clear()
    p = client.get(f"/api/v1/public/proposals/{proposals.public_url(uuid.UUID(q['id'])).rsplit('/', 1)[1]}").json()
    assert p["tenant"] == "Los Olivos" and "Los Olivos" in p["payment"]["text"] and "Hacienda Nueva" not in str(p)
    assert p["event_type_label"] == "Quinceañera" and p["event_type"] == "XV_ANOS"
    assert (p["brand"]["name"], p["brand"]["proposal_note"], p["brand"]["contact_phone"]) == ("Los Olivos", "Gracias", "5512345678")
    assert p["brand"]["palette"] == palette("#0A7D5A", r.json()["brand"]["dark_color"])


def _patch(client, owner, tid, body):
    r = client.patch(f"{P}/tenants/{tid}/config", headers=owner, json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_dos_personas_a_la_vez_no_se_pisan(client, owner, company):
    tid = company(template="BODAS_GALAS")
    item = _config(client, owner, tid)["catalog"][0]
    _patch(client, owner, tid, {"locations": [{"name": "Patio", "banquet_capacity": 200}],
                                "users": [{"full_name": "Vendedora", "email": "v@pisar.example", "role": "SALES", "password": "ventas12345"}]})
    c = _config(client, owner, tid)
    patio, seller = c["locations"][0], next(u for u in c["users"] if u["role"] == "SALES")
    # una persona
    _patch(client, owner, tid, {"rules": {"tax_percentage": "8"}, "catalog": [{"id": item["id"], "unit_price": "850", "available_in_quoter": True}],
                                "crm": {"event_types": [{"code": "BODA", "label": "Bodorrio", "active": True}], "stage_labels": {"NEW": "Recién"}},
                                "plan": {"modules": {"AMBIENTACION_IA": False}}, "locations": [{"id": patio["id"], "banquet_capacity": 350}],
                                "users": [{"id": seller["id"], "role": "ADMIN"}]})
    # la otra, que abrió la pantalla antes, cambia lo de al lado
    c = _patch(client, owner, tid, {"rules": {"quote_validity_days": 15}, "catalog": [{"id": item["id"], "item_name": "Otro nombre"}],
                                    "crm": {"event_types": [{"code": "XV_ANOS", "label": "Quince", "active": True}], "stage_labels": {"WON": "Cerrado"}},
                                    "plan": {"modules": {"CROQUIS_2D": True}}, "locations": [{"id": patio["id"], "name": "Patio Real"}],
                                    "users": [{"id": seller["id"], "full_name": "Ana"}]})
    saved = next(i for i in c["catalog"] if i["id"] == item["id"])
    assert (saved["item_name"], saved["unit_price"], saved["available_in_quoter"]) == ("Otro nombre", "850.00", True)
    assert (c["rules"]["tax_percentage"], c["rules"]["quote_validity_days"]) == ("8.00", 15)
    assert {t["code"]: t["label"] for t in c["crm"]["event_types"]}["BODA"] == "Bodorrio"
    assert (c["crm"]["stage_labels"]["NEW"], c["crm"]["stage_labels"]["WON"]) == ("Recién", "Cerrado")
    assert "AMBIENTACION_IA" not in c["tenant"]["modules"] and "CROQUIS_2D" in c["tenant"]["modules"]
    assert (c["locations"][0]["name"], c["locations"][0]["banquet_capacity"]) == ("Patio Real", 350)
    assert next((u["full_name"], u["role"]) for u in c["users"] if u["id"] == seller["id"]) == ("Ana", "ADMIN")


def test_dar_por_buenas_las_reglas_no_cambia_ninguna_y_otra_plantilla_pide_revisarlas_de_nuevo(client, owner, company):
    tid, other = company(template="BODAS_GALAS"), company("Otra")
    _patch(client, owner, tid, {"rules": {"extra_guest_price": "1500"}})
    c = _patch(client, owner, tid, {"rules": {}})
    assert c["rules"]["extra_guest_price"] == "1500.00" and _check(c, "rules")["done"]
    for source in ({"from_tenant_id": other}, {"template": "CORPORATIVO"}):
        _patch(client, owner, tid, {"rules": {}})
        c = client.post(f"{P}/tenants/{tid}/config/apply", headers=owner, json=source).json()
        assert not _check(c, "rules")["done"], source


def test_reglas_que_juntas_no_cuadran_se_rechazan_con_su_campo(client, owner, company):
    tid = company()
    r = client.patch(f"{P}/tenants/{tid}/config", headers=owner, json={"rules": {"deposit_percentage": "90"}})
    assert r.status_code == 422 and r.json()["detail"][0]["loc"][:2] == ["body", "rules"]
    r = client.patch(f"{P}/tenants/{tid}/config", headers=owner, json={"rules": {"cancellation_policy_json": [{"min_days_before": 0, "refund_percentage": "150"}]}})
    assert r.status_code == 422 and "cancellation_policy_json" in r.json()["detail"][0]["loc"]


@pytest.mark.parametrize("body", [
    {"locations": [{"name": "   "}]}, {"locations": [{"banquet_capacity": 10}]}, {"brand": {"brand_name": "a\x00b"}}, {"plan": {"max_users": 3_000_000_000}},
    {"company": {"website": "mailto:a@b.com"}}, {"company": {"website": "javascript:alert(1)"}}, {"company": {"timezone": "America"}},
])
def test_datos_que_no_sirven_se_rechazan(client, owner, company, body):
    assert client.patch(f"{P}/tenants/{company()}/config", headers=owner, json=body).status_code == 422


def test_sitio_web_con_mayusculas_del_celular(client, owner, company):
    assert _patch(client, owner, company(), {"company": {"website": "Https://Olivos.mx/bodas"}})["company"]["website"] == "https://Olivos.mx/bodas"


def test_sin_precio_sale_del_cotizador_y_la_cortesia_no_se_oculta_sola(client, owner, company, db):
    tid = company(template="BODAS_GALAS")
    item = _config(client, owner, tid)["catalog"][0]
    row = lambda c: next(i for i in c["catalog"] if i["id"] == item["id"])  # noqa: E731
    assert not row(_patch(client, owner, tid, {"catalog": [{"id": item["id"], "unit_price": "0", "available_in_quoter": True}]}))["available_in_quoter"]
    db.get(DecorationCatalog, uuid.UUID(item["id"])).available_in_quoter = True  # cortesía que el salón puso en A08
    db.commit()
    assert row(_patch(client, owner, tid, {"catalog": [{"id": item["id"], "item_name": "Cortesía"}]}))["available_in_quoter"]


def test_limite_de_usuarios_y_conceptos_archivados(client, owner, company):
    tid = company(template="BODAS_GALAS")
    item = _config(client, owner, tid)["catalog"][0]
    _patch(client, owner, tid, {"plan": {"max_users": 1}, "catalog": [{"id": item["id"], "archived": True}]})
    user = {"full_name": "B", "email": "b@limite.example", "role": "SALES", "password": "ventas12345"}
    assert client.patch(f"{P}/tenants/{tid}/config", headers=owner, json={"users": [user]}).status_code == 409
    assert client.patch(f"{P}/tenants/{tid}/config", headers=owner, json={"catalog": [{"id": item["id"], "item_name": "X"}]}).status_code == 409


def test_cambiar_rol_o_correo_cierra_la_sesion_y_el_nombre_no(client, owner, company):
    tid = company()
    login = {"email": "s@sesion.example", "password": "ventas12345"}
    user = next(u for u in _patch(client, owner, tid, {"users": [{"full_name": "S", "role": "SALES", **login}]})["users"] if u["email"] == login["email"])
    for change, alive in (({"full_name": "Otra"}, True), ({"role": "ADMIN"}, False), ({"email": "s2@sesion.example"}, False)):
        client.cookies.clear()
        h = {"Authorization": "Bearer " + client.post("/api/v1/auth/login", json=login, headers={"X-Client-Type": "native"}).json()["access_token"]}
        _patch(client, owner, tid, {"users": [{"id": user["id"], **change}]})
        client.cookies.clear()
        assert (client.get("/api/v1/me", headers=h).status_code == 200) is alive, change


def test_la_frase_se_puede_dejar_vacia(client, owner, company):
    tid = company("Salón Rojo · Banquetes")
    assert _config(client, owner, tid)["brand"]["tagline"] == "Banquetes"
    assert _patch(client, owner, tid, {"brand": {"tagline": ""}})["brand"]["tagline"] is None


def test_logo_casi_blanco_se_explica_y_uno_acostado_se_endereza(client, owner, company):
    tid = company()
    buf = io.BytesIO()
    Image.new("RGBA", (300, 100), (255, 255, 255, 255)).save(buf, "PNG")
    r = client.put(f"{P}/tenants/{tid}/logo", files={"file": ("l.png", buf.getvalue())}, headers=owner)
    assert r.status_code == 422 and "fondos claros" in r.json()["detail"]
    buf, exif = io.BytesIO(), Image.Exif()
    exif[0x0112] = 6
    Image.new("RGB", (300, 100), "#204060").save(buf, "JPEG", exif=exif)
    url = client.put(f"{P}/tenants/{tid}/logo", files={"file": ("l.jpg", buf.getvalue())}, headers=owner).json()["brand"]["logo_url"]
    size = Image.open(io.BytesIO(client.get(url).content)).size
    assert size[1] > size[0]
    client.delete(f"{P}/tenants/{tid}/logo", headers=owner)
    assert not _check(_config(client, owner, tid), "brand")["done"], "subir y quitar un logo no es revisar la marca"


def test_el_bot_usa_el_nombre_comercial_y_entiende_los_tipos_de_la_empresa(client, owner, company):
    tid = company(template="CORPORATIVO")
    _patch(client, owner, tid, {"brand": {"brand_name": "Los Olivos"}, "crm": {"event_types": [
        {"code": "OTRO", "label": "Bautizo", "active": True}, {"code": "BODA", "label": "Boda", "active": True}]}})

    def says(text, phone):
        body = json.dumps({"exp": int(time.time()) + 60, "tenant_id": tid, "phone": phone, "args": {"text": text, "event_type": "CORPORATIVO"}}).encode()
        return client.post("/api/v1/internal/whatsapp/tools/find-or-create-lead", content=body, headers={"X-Signature": ai.sign(body)}).json()

    lead = says("cotización para una cena de empresa", "+528110000001")
    assert (lead["event_type"], lead["event_type_label"], lead["tenant"]) == ("ANIVERSARIO", "Cena de empresa", "Los Olivos")
    assert says("quiero un BAUTIZO", "+528110000002")["event_type"] == "OTRO"
    assert says("una convencion para 200", "+528110000003")["event_type"] == "CORPORATIVO"
    assert says("hola", "+528110000004")["said_event_type"] is None


def test_un_nombre_igual_al_de_fabrica_no_cambia_como_habla_el_bot():
    from app.models import EventType
    from app.tenant_settings import own_event_label

    s = TenantSettings(event_types={"BODA": {"label": "Boda", "active": True}, "XV_ANOS": {"label": "Quinceañera", "active": True}})
    assert own_event_label(s, EventType.BODA) is None and own_event_label(s, EventType.XV_ANOS) == "Quinceañera"


# ---------- ronda 2 ----------
def _together(*calls):
    """Las llamadas a la vez, cada una en su hilo y su conexión."""
    barrier = Barrier(len(calls))

    def go(call):
        barrier.wait()
        return call().status_code

    with ThreadPoolExecutor(len(calls)) as pool:
        return list(pool.map(go, calls))


def _admin(db, tid):
    return {"Authorization": f"Bearer {create_token(db.scalar(select(User).where(User.tenant_id == uuid.UUID(tid), User.role == UserRole.ADMIN)))}"}


def test_el_salon_y_la_plataforma_guardan_reglas_a_la_vez_sin_dejarlas_invalidas(client, owner, company, db):
    tid = company()
    headers = _admin(db, tid)
    start = {**_config(client, owner, tid)["rules"], "second_payment_days_before": 40, "final_payment_days_before": 10}
    start.pop("updated_at")
    for _ in range(40):
        assert client.put("/api/v1/business-rules", headers=headers, json=start).status_code == 200
        codes = _together(lambda: client.put("/api/v1/business-rules", headers=headers, json={**start, "second_payment_days_before": 20}),
                          lambda: client.patch(f"{P}/tenants/{tid}/config", headers=owner, json={"rules": {"final_payment_days_before": 30}}))
        assert codes[0] == 200 and codes[1] in (200, 422)
        rules = _config(client, owner, tid)["rules"]
        assert rules["second_payment_days_before"] > rules["final_payment_days_before"]


def test_guardar_reglas_mientras_ventas_cotiza_no_se_traba(client, owner, company, db):
    tid = company()
    headers = _admin(db, tid)
    lead = client.post("/api/v1/crm/leads", headers=headers, json={"first_name": "Ana", "phone": "8112345678", "source": "WEB"}).json()["id"]
    for _ in range(20):
        assert _together(lambda: client.patch(f"{P}/tenants/{tid}/config", headers=owner, json={"rules": {}}),
                         lambda: client.post("/api/v1/quotations", headers=headers, json={"lead_id": lead})) == [200, 201]


def test_dos_altas_a_la_vez_no_pasan_juntas_el_limite(client, owner, company, monkeypatch):
    tid = company()
    check = modules.check_count_limit
    monkeypatch.setattr(modules, "check_count_limit", lambda *a: (time.sleep(0.3), check(*a)))  # sin candado, las cuatro contarían 0
    _patch(client, owner, tid, {"plan": {"max_locations": 1}})
    codes = _together(*[lambda n=n: client.patch(f"{P}/tenants/{tid}/config", headers=owner, json={"locations": [{"name": f"Patio {n}"}]}) for n in range(4)])
    assert codes.count(200) == 1 and len(_config(client, owner, tid)["locations"]) == 1


def test_un_tipo_de_evento_guarda_solo_lo_que_cambio(client, owner, company):
    tid = company()
    _patch(client, owner, tid, {"crm": {"event_types": [{"code": "BODA", "label": "Bodorrio"}]}})
    c = _patch(client, owner, tid, {"crm": {"event_types": [{"code": "BODA", "active": False}]}})
    assert next(t for t in c["crm"]["event_types"] if t["code"] == "BODA") == {"code": "BODA", "label": "Bodorrio", "active": False}


def test_un_concepto_sin_precio_no_se_cotiza_ni_se_cobra_ni_lo_ofrece_el_bot(client, owner, company, db):
    tid = company(template="BODAS_GALAS")
    item = next(i for i in _config(client, owner, tid)["catalog"] if i["item_name"] == "Barra libre nacional")
    c = _patch(client, owner, tid, {"catalog": [{"id": item["id"], "available_in_quoter": True}]})
    assert not next(i for i in c["catalog"] if i["id"] == item["id"])["available_in_quoter"]
    offered = lambda: any("Barra libre nacional" in d["text"] for d in knowledge_docs(db, uuid.UUID(tid)))  # noqa: E731
    assert not offered()
    _patch(client, owner, tid, {"catalog": [{"id": item["id"], "unit_price": "250"}]})
    assert offered()


@pytest.mark.parametrize("text,expected", [
    ("nos casamos, sera una boda civil", "BODA"), ("es un evento corporativo, una cena de empresa", "ANIVERSARIO"),
    ("somos una empresa y queremos un bautizo", "OTRO"), ("el aniversario de mis papas", None),
])
def test_el_nombre_propio_gana_aunque_el_mensaje_traiga_otra_palabra_conocida(text, expected):
    s = TenantSettings(event_types={"BODA": {"label": "Boda civil", "active": True}, "OTRO": {"label": "Bautizo", "active": True},
                                    "ANIVERSARIO": {"label": "Cena de empresa", "active": True}})
    found = event_type_in(s, text)
    assert (found.value if found else None) == expected


def test_dejar_de_ofrecer_un_tipo_no_afecta_a_quien_ya_tiene_propuesta(client, owner, company, db):
    tid = company()
    _patch(client, owner, tid, {"crm": {"event_types": [{"code": "BODA", "active": False}]}})

    def offered(phone, kind):
        body = json.dumps({"exp": int(time.time()) + 60, "tenant_id": tid, "phone": phone, "args": {"event_type": kind}}).encode()
        lead = client.post("/api/v1/internal/whatsapp/tools/find-or-create-lead", content=body, headers={"X-Signature": ai.sign(body)}).json()
        return lead["event_type_offered"], lead["lead_id"]

    assert offered("+528110000001", "XV_ANOS")[0] is True
    before, lead_id = offered("+528110000002", "BODA")
    assert before is False
    q = client.post("/api/v1/quotations", headers=_admin(db, tid), json={"lead_id": lead_id}).json()["id"]
    db.get(Quotation, uuid.UUID(q)).status = QuotationStatus.SENT
    db.commit()
    assert offered("+528110000002", "BODA")[0] is True


def test_dejar_de_ofrecer_un_tipo_no_afecta_a_quien_ya_aparto(db, client, owner, company):
    tid = company()
    c = _patch(client, owner, tid, {"crm": {"event_types": [{"code": "BODA", "active": False}]}, "locations": [{"name": "Jardín"}]})
    lead = Lead(tenant_id=uuid.UUID(tid), first_name="Ana", phone="+528110000009", event_type=EventType.BODA, source=LeadSource.WHATSAPP)
    db.add(lead)
    db.flush()
    assert not _offered(db, lead, settings_of(db, lead.tenant_id))
    db.add(DateHold(tenant_id=lead.tenant_id, lead_id=lead.id, location_id=uuid.UUID(c["locations"][0]["id"]), hold_date=clock.now_utc().date(),
                    status=HoldStatus.ACTIVE, expires_at=clock.now_utc() + timedelta(hours=1)))
    db.flush()
    assert _offered(db, lead, settings_of(db, lead.tenant_id))


def test_el_candado_del_plan_trae_el_limite_de_este_momento(client, owner, company, db):
    tid = company()
    stale = db.get(Tenant, uuid.UUID(tid))
    assert stale.max_locations is None
    _patch(client, owner, tid, {"plan": {"max_locations": 7}})
    assert modules.lock_tenant(db, stale.id).max_locations == 7


def test_los_espacios_de_mas_en_el_nombre_se_juntan(client, owner, company):
    c = _patch(client, owner, company(), {"brand": {"brand_name": "Los  Encinos\n del Río"}, "company": {"name": "Los\tEncinos"}})
    assert (c["brand"]["brand_name"], c["company"]["name"]) == ("Los Encinos del Río", "Los Encinos")


def test_volver_a_los_colores_de_fabrica_da_la_paleta_de_fabrica_y_la_opcion_actual_del_menu_se_lee():
    assert palette("#2036c7", "#1E31B8") == DEFAULT_PALETTE
    for primary, dark in (("#5651FD", "#092589"), ("#FFFF00", "#000000"), ("#FF66AA", "#00FF00"), ("#0A7D5A", "#1B0A33")):
        p = palette(primary, dark)
        active = "#" + "".join(f"{round(0.75 * int(p['dark'][i:i + 2], 16) + 0.25 * int(p['primary'][i:i + 2], 16)):02X}" for i in (1, 3, 5))
        assert contrast(p["soft"], active) >= 4.5 and contrast(p["soft"], "#FFFFFF") >= 1.39


@pytest.mark.parametrize("name", ["   ", "a\u0000b"])
def test_una_empresa_no_nace_sin_un_nombre_que_se_vea(client, owner, name):
    r = client.post(f"{P}/tenants", headers=owner, json={"name": name, "admin": {"email": "x@empresa.example", "full_name": "X", "password": "segura1234"}})
    assert r.status_code == 422


def test_guardar_un_solo_color_conserva_el_otro_que_se_veia(client, owner, company, db):
    tid = company()
    before = _config(client, owner, tid)["brand"]
    assert before["palette"] == DEFAULT_PALETTE
    saved = client.patch(f"{P}/tenants/{tid}/config", headers=owner, json={"brand": {"primary_color": "#0A7D5A"}}).json()["brand"]
    assert (saved["primary_color"], saved["dark_color"]) == ("#0A7D5A", before["dark_color"])
    assert saved["palette"]["dark"] == before["palette"]["dark"]

    # guardada antes del 01/01/2027: solo el color principal, con el menú azul noche de fábrica de entonces
    s = db.get(TenantSettings, uuid.UUID(tid))
    s.dark_color = None
    db.commit()
    old = _config(client, owner, tid)["brand"]
    assert old["dark_color"] == old["palette"]["dark"] == "#121C2A"
