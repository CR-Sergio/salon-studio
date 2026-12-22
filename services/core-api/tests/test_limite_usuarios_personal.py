"""El límite de usuarios del plan cuenta solo al personal (ADMIN y SALES), no a los anfitriones · DECISIONES.md, bucle #25."""
import pytest

from app.models import User, UserRole
from app.security import create_token, hash_password


@pytest.fixture
def owner(db):
    u = User(tenant_id=None, email="duenio@plataforma.example", full_name="Dueño", role=UserRole.PLATFORM_OWNER, password_hash=hash_password("x" * 10), totp_enabled=True)
    db.add(u)
    db.commit()
    return {"Authorization": f"Bearer {create_token(u, mfa=True)}"}


def test_los_anfitriones_no_cuentan_en_el_limite_de_usuarios(client, db, owner):
    body = {"name": "Chico", "max_users": 2, "admin": {"email": "a@chico.example", "full_name": "A", "password": "segura1234"}}
    t = client.post("/api/v1/platform/tenants", json=body, headers=owner).json()
    db.add(User(tenant_id=t["id"], email="host@chico.example", full_name="Host", role=UserRole.HOST, password_hash=hash_password("x" * 10)))
    db.commit()

    assert client.get("/api/v1/platform/tenants", headers=owner).json()[0]["users"] == 1
    url = f"/api/v1/platform/tenants/{t['id']}/users"
    r = client.post(url, json={"email": "v@chico.example", "full_name": "V", "password": "segura1234", "role": "SALES"}, headers=owner)
    assert r.status_code == 201
    r = client.post(url, json={"email": "w@chico.example", "full_name": "W", "password": "segura1234", "role": "SALES"}, headers=owner)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "LIMIT_REACHED"
