"""Personalización por empresa · DEC 23/12/2026."""
import io
import uuid
from datetime import timedelta

import pytest
from PIL import Image
from sqlalchemy import select

from app import clock
from app.branding import DEFAULT_PALETTE, contrast, palette
from app.models import Coupon, DecorationCatalog, Tenant, TenantSettings, User, UserRole
from app.security import create_token, hash_password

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


@pytest.mark.parametrize("primary", ["#FFFF00", "#FFFFFF", "#000000", "#FF69B4", "#00FFCC", "#7F7F7F", "#1F5C99"])
@pytest.mark.parametrize("dark", [None, "#FFFFFF", "#000000", "#88CC44"])
def test_cualquier_color_de_marca_da_textos_legibles(primary, dark):
    p = palette(primary, dark)
    assert contrast(p["primary"], "#FFFFFF") >= 4.5  # texto blanco del botón
    assert contrast(p["dark"], "#FFFFFF") >= 7  # menú lateral
    assert contrast(p["soft"], p["dark"]) >= 4.5  # opción activa del menú
    assert contrast(p["ink"], p["soft"]) >= 4.5  # etiquetas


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
        "rules": rules, "plan": {"modules": [], "max_users": 3},
        "locations": [{"name": "Patio", "banquet_capacity": 200}],
        "catalog": [{**banquet, "unit_price": "850", "available_in_quoter": True}],
        "users": [{"full_name": "Vendedora", "email": "Ventas@Quinta.example", "role": "SALES", "password": "ventas12345"}]})
    assert r.status_code == 200, r.text
    c = r.json()
    assert c["last_change"]["user"] == "Dueño" and all(x["done"] for x in c["checklist"])
    login = client.post("/api/v1/auth/login", json={"email": "ventas@quinta.example", "password": "ventas12345"}, headers={"X-Client-Type": "native"})
    h = {"Authorization": f"Bearer {login.json()['access_token']}"}
    plan = client.get("/api/v1/me", headers=h).json()["tenant"]
    assert plan["brand"]["name"] == "Quinta Real" and plan["brand"]["website"] == "https://quintareal.example" and plan["modules"] == ["CORE"]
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
        "brand": {"tagline": "No debe quedar"}, "crm": {"stage_labels": {"NEW": "Tampoco"}}, "plan": {"modules": ["CROQUIS_2D"]},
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
