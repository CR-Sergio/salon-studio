"""Issue 129: la app de recepción distingue una cuenta quitada o con contraseña nueva de una sesión vencida por tiempo."""
import uuid
from datetime import timedelta

import jwt
import pytest

from app import clock
from app.config import JWT_SECRET
from app.models import User, UserRole

WORKERS = "/api/v1/users/workers"


def token(user_id, tenant_id, sv=0, minutes=60, secret=JWT_SECRET):
    payload = {"sub": str(user_id), "tenant_id": str(tenant_id), "sv": sv, "exp": clock.now_utc() + timedelta(minutes=minutes)}
    return {"Authorization": f"Bearer {jwt.encode(payload, secret, algorithm='HS256')}"}


@pytest.fixture
def worker(client, make_user, db):
    _, admin = make_user(UserRole.ADMIN)
    body = {"full_name": "Recepción", "email": "puerta@salon.example", "password": "puerta2026"}
    wid = client.post(WORKERS, json=body, headers=admin).json()["id"]
    return {"id": wid, "tenant": db.get(User, uuid.UUID(wid)).tenant_id, "admin": admin}


def answer(client, headers):
    r = client.get("/api/v1/events", headers=headers)
    detail = r.json()["detail"]
    return r.status_code, detail["code"] if isinstance(detail, dict) else detail


@pytest.mark.parametrize("minutes", [60, -60], ids=["vigente", "ademas_vencida"])
@pytest.mark.parametrize("change", ["quitar", "contrasena"])
def test_una_cuenta_quitada_o_con_contrasena_nueva_contesta_sesion_revocada(client, worker, change, minutes):
    url = f"{WORKERS}/{worker['id']}"
    r = client.delete(url, headers=worker["admin"]) if change == "quitar" else client.patch(url, json={"password": "otra-clave-2026"}, headers=worker["admin"])
    assert r.status_code in (200, 204), r.text
    assert answer(client, token(worker["id"], worker["tenant"], minutes=minutes)) == (401, "SESSION_REVOKED")


def test_vencida_o_mal_firmada_no_dice_nada_de_la_cuenta(client, worker):
    assert answer(client, token(worker["id"], worker["tenant"], minutes=-60)) == (401, "No autenticado")
    for user_id, sv in ((uuid.uuid4(), 0), (worker["id"], 7)):
        for minutes in (60, -60):
            forged = token(user_id, worker["tenant"], sv=sv, minutes=minutes, secret="otra-clave-que-no-es-la-del-servidor-000")
            assert answer(client, forged) == (401, "No autenticado")
