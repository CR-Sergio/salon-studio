"""SRS §5 POST /api/v1/crm/leads, CRUD del Kanban (SRS §3) y aislamiento multi-tenant (SRS §6 Fase 1)."""
import uuid

from sqlalchemy import select

from app.models import Lead, Location, Tenant, UserRole

AMBIANCE = {"selected_decoration_ids": ["mantel-velvet", "silla-crossback"], "lighting_preset": "WARM"}
NEW_LEAD = {"first_name": "Camila Herrera", "phone": "+52 81 8249 1120", "budget": "380000", "event_type": "BODA",
            "guest_count": 220, "tentative_date": "2027-03-20", "source": "WHATSAPP", "ambiance_preferences": AMBIANCE}


def test_crear_lead_entra_en_new(client, make_user):
    user, h = make_user()
    r = client.post("/api/v1/crm/leads", json={**NEW_LEAD, "stage": "WON"}, headers=h)  # stage se ignora
    assert r.status_code == 201
    body = r.json()
    assert body["stage"] == "NEW"
    assert body["first_name"] == "Camila Herrera" and body["budget"] == "380000.00"
    assert body["ambiance_preferences"] == {**AMBIANCE, "location_photo_id": None}


def test_crear_lead_valida_campos(client, make_user):
    _, h = make_user()
    assert client.post("/api/v1/crm/leads", json={"phone": "+52 81 1111 1111"}, headers=h).status_code == 422
    assert client.post("/api/v1/crm/leads", json={"first_name": "X"}, headers=h).status_code == 422
    assert client.post("/api/v1/crm/leads", json={**NEW_LEAD, "budget": "-1"}, headers=h).status_code == 422
    assert client.post("/api/v1/crm/leads", json={**NEW_LEAD, "score": 101}, headers=h).status_code == 422
    # valores que no caben en la columna: 422, nunca 500
    assert client.post("/api/v1/crm/leads", json={**NEW_LEAD, "budget": "200000200000"}, headers=h).status_code == 422
    assert client.post("/api/v1/crm/leads", json={**NEW_LEAD, "budget": "10.123"}, headers=h).status_code == 422
    assert client.post("/api/v1/crm/leads", json={**NEW_LEAD, "guest_count": 2**31}, headers=h).status_code == 422


def test_listar_filtrar_y_editar(client, make_user):
    _, h = make_user()
    a = client.post("/api/v1/crm/leads", json=NEW_LEAD, headers=h).json()
    client.post("/api/v1/crm/leads", json={**NEW_LEAD, "first_name": "Gala Banregio", "event_type": "CORPORATIVO"}, headers=h)
    assert len(client.get("/api/v1/crm/leads", headers=h).json()) == 2
    assert [x["first_name"] for x in client.get("/api/v1/crm/leads?event_type=CORPORATIVO", headers=h).json()] == ["Gala Banregio"]
    assert len(client.get("/api/v1/crm/leads?q=camila", headers=h).json()) == 1

    r = client.patch(f"/api/v1/crm/leads/{a['id']}", json={"next_action": "Enviar brochure", "guest_count": 250}, headers=h)
    assert r.status_code == 200 and r.json()["guest_count"] == 250 and r.json()["first_name"] == "Camila Herrera"
    assert client.patch(f"/api/v1/crm/leads/{a['id']}", json={"first_name": None}, headers=h).status_code == 422


def test_mover_de_etapa(client, make_user):
    _, h = make_user()
    lead = client.post("/api/v1/crm/leads", json=NEW_LEAD, headers=h).json()
    url = f"/api/v1/crm/leads/{lead['id']}/stage"
    for stage in ("CONTACTED", "APPOINTMENT", "PROPOSAL_SENT", "QUALIFIED", "LOST", "NEW"):
        r = client.patch(url, json={"stage": stage}, headers=h)
        assert r.status_code == 200 and r.json()["stage"] == stage
    assert client.patch(url, json={"stage": "INVENTADA"}, headers=h).status_code == 422
    # DEC P-6: a WON solo con el anticipo
    assert client.patch(url, json={"stage": "WON"}, headers=h).status_code == 409


def test_aislamiento_entre_tenants(client, make_user):
    _, h_a = make_user()
    _, h_b = make_user(role=UserRole.ADMIN)
    lead_a = client.post("/api/v1/crm/leads", json=NEW_LEAD, headers=h_a).json()
    url = f"/api/v1/crm/leads/{lead_a['id']}"

    assert client.get("/api/v1/crm/leads", headers=h_b).json() == []
    assert client.get(url, headers=h_b).status_code == 404
    assert client.patch(url, json={"first_name": "Hackeado"}, headers=h_b).status_code == 404
    assert client.patch(url + "/stage", json={"stage": "LOST"}, headers=h_b).status_code == 404
    assert client.delete(url, headers=h_b).status_code == 404
    # sigue intacto para su dueño
    assert client.get(url, headers=h_a).json()["first_name"] == "Camila Herrera"


def test_no_se_puede_asignar_usuario_o_recinto_de_otro_tenant(client, make_user, db):
    _, h_a = make_user()
    user_b, _ = make_user()
    loc_b = Location(name="Salón ajeno", tenant_id=user_b.tenant_id)
    db.add(loc_b)
    db.commit()
    assert client.post("/api/v1/crm/leads", json={**NEW_LEAD, "assigned_user_id": str(user_b.id)}, headers=h_a).status_code == 422
    assert client.post("/api/v1/crm/leads", json={**NEW_LEAD, "preferred_location_id": str(loc_b.id)}, headers=h_a).status_code == 422
    assert client.post("/api/v1/crm/leads", json={**NEW_LEAD, "assigned_user_id": str(uuid.uuid4())}, headers=h_a).status_code == 422


def test_usuarios_del_tenant(client, make_user):
    user_a, h_a = make_user()
    make_user()  # otro tenant
    ids = [u["id"] for u in client.get("/api/v1/users", headers=h_a).json()]
    assert ids == [str(user_a.id)]


def test_listas_cerradas_de_tipo_y_origen(client, make_user):
    _, h = make_user()
    for et in ("BODA", "XV_ANOS", "CORPORATIVO", "ANIVERSARIO", "OTRO"):
        assert client.post("/api/v1/crm/leads", json={**NEW_LEAD, "event_type": et}, headers=h).status_code == 201
    for src in ("WHATSAPP", "WEB", "REDES_SOCIALES", "REFERIDO", "MANUAL"):
        assert client.post("/api/v1/crm/leads", json={**NEW_LEAD, "source": src}, headers=h).status_code == 201
    assert client.post("/api/v1/crm/leads", json={**NEW_LEAD, "event_type": "Boda"}, headers=h).status_code == 422
    assert client.post("/api/v1/crm/leads", json={**NEW_LEAD, "source": "TELEGRAM"}, headers=h).status_code == 422
    assert client.get("/api/v1/crm/leads?source=TELEGRAM", headers=h).status_code == 422


def test_preferencias_de_ambientacion_con_forma_del_srs(client, make_user):
    """DEC P-19: forma de SRS §5 /ai/render-decoration."""
    _, h = make_user()
    full = {"location_photo_id": "6f1c2b9e-0000-4000-8000-000000000001", "selected_decoration_ids": ["a", "b"], "lighting_preset": "RGB_PARTY"}
    assert client.post("/api/v1/crm/leads", json={**NEW_LEAD, "ambiance_preferences": full}, headers=h).json()["ambiance_preferences"] == full
    only_ids = {"selected_decoration_ids": []}
    assert client.post("/api/v1/crm/leads", json={**NEW_LEAD, "ambiance_preferences": only_ids}, headers=h).status_code == 201
    for bad in ({}, {"selected_decoration_ids": "a"}, {"selected_decoration_ids": [], "lighting_preset": "NEON"},
                {"selected_decoration_ids": [], "location_photo_id": "no-uuid"}, {"selected_decoration_ids": [], "mantel": "Velvet"}):
        assert client.post("/api/v1/crm/leads", json={**NEW_LEAD, "ambiance_preferences": bad}, headers=h).status_code == 422, bad


def test_archivar_solo_admin_y_conserva_historial(client, make_user, db):
    """DEC: borrado = archivado (soft delete), solo ADMIN · Operativo §2.6."""
    _, h_admin = make_user(role=UserRole.ADMIN)
    lead = client.post("/api/v1/crm/leads", json=NEW_LEAD, headers=h_admin).json()
    url = f"/api/v1/crm/leads/{lead['id']}"

    assert client.delete(url, headers=h_admin).status_code == 204
    assert client.delete(url, headers=h_admin).status_code == 204  # idempotente
    assert [x["id"] for x in client.get("/api/v1/crm/leads", headers=h_admin).json()] == []  # fuera del Kanban
    detail = client.get(url, headers=h_admin).json()
    assert detail["archived_at"] is not None  # se puede consultar
    assert db.scalar(select(Lead).where(Lead.id == uuid.UUID(lead["id"]))) is not None  # sigue en la base
    assert client.patch(url, json={"next_action": "x"}, headers=h_admin).status_code == 409
    assert client.patch(url + "/stage", json={"stage": "LOST"}, headers=h_admin).status_code == 409
    # el teléfono de un archivado sigue avisando como posible duplicado (re-engagement)
    dup = client.post("/api/v1/crm/leads", json=NEW_LEAD, headers=h_admin).json()
    assert dup["possible_duplicates"][0]["archived_at"] is not None


def test_ventas_no_puede_archivar(client, make_user, db):
    admin, _ = make_user(role=UserRole.ADMIN)
    _, h_sales = make_user(role=UserRole.SALES, tenant=db.get(Tenant, admin.tenant_id))
    lead = client.post("/api/v1/crm/leads", json=NEW_LEAD, headers=h_sales).json()
    assert client.delete(f"/api/v1/crm/leads/{lead['id']}", headers=h_sales).status_code == 403
    assert len(client.get("/api/v1/crm/leads", headers=h_sales).json()) == 1
