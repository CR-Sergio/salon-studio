"""Operativo §1.1 · DEC P-3: responsable del lead y filtro Vendedor son personal del CRM (ADMIN y SALES)."""
from app.models import Tenant, UserRole

LEAD = {"first_name": "Camila Herrera", "phone": "+52 81 8249 1120"}


def test_usuarios_no_lista_anfitriones(client, make_user, db):
    admin, h = make_user(role=UserRole.ADMIN)
    tenant = db.get(Tenant, admin.tenant_id)
    sales, _ = make_user(role=UserRole.SALES, tenant=tenant)
    host, _ = make_user(role=UserRole.HOST, tenant=tenant)
    ids = {u["id"] for u in client.get("/api/v1/users", headers=h).json()}
    assert str(admin.id) in ids and str(sales.id) in ids
    assert str(host.id) not in ids


def test_responsable_no_puede_ser_anfitrion(client, make_user, db):
    admin, h = make_user(role=UserRole.ADMIN)
    tenant = db.get(Tenant, admin.tenant_id)
    host, _ = make_user(role=UserRole.HOST, tenant=tenant)
    sales, _ = make_user(role=UserRole.SALES, tenant=tenant)
    assert client.post("/api/v1/crm/leads", json={**LEAD, "assigned_user_id": str(host.id)}, headers=h).status_code == 422
    ok = client.post("/api/v1/crm/leads", json={**LEAD, "assigned_user_id": str(sales.id)}, headers=h)
    assert ok.status_code == 201
    r = client.patch(f"/api/v1/crm/leads/{ok.json()['id']}", json={"assigned_user_id": str(host.id)}, headers=h)
    assert r.status_code == 422
