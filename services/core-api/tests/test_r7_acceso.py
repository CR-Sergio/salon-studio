"""#127 · P-43: la contraseña del anfitrión con acentos o eñes que pasa de 72 bytes se rechaza con un aviso, no con un 500."""
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.hosts import new_invite
from app.main import app
from app.models import Lead, User, UserRole
from tests.test_sprint11 import env  # noqa: F401


def test_contrasena_de_mas_de_72_bytes_avisa_y_el_enlace_sigue_sirviendo(client, db, env):  # noqa: F811
    url = new_invite(db, db.scalar(select(Lead)), db.scalar(select(User.id).where(User.role == UserRole.HOST)))
    db.commit()
    path = f"/api/v1/public/host-invites/{url.rsplit('/', 1)[1]}"
    larga = "canción-" * 9
    assert len(larga) == 72 < len(larga.encode())
    body = {"email": "anfitriona@example.com", "password": larga}

    r = TestClient(app, raise_server_exceptions=False).post(path, json=body)

    assert r.status_code == 422, r.text
    assert "demasiado larga" in r.json()["detail"]
    assert client.post(path, json={**body, "password": "canción-" * 8}).status_code == 200
