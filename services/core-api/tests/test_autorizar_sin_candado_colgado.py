"""#35 · B03: un 403 de authorize-send no deja la fila de la invitación bloqueada para otra conexión (SPRINT11_DISENO R3b)."""
import pytest
from sqlalchemy import text

from app.db import SessionLocal, engine, get_db
from app.main import app
from tests.test_sprint11 import LOPEZ, authorize, env, send_all, setup_guests  # noqa: F401


@pytest.fixture
def sesion_que_sigue_abierta():
    """get_db cierra la sesión después de responder; aquí queda abierta para ver lo que el 403 deja tomado."""
    abiertas = []

    def get_db_abierta():
        s = SessionLocal()
        abiertas.append(s)
        yield s

    app.dependency_overrides[get_db] = get_db_abierta
    yield
    app.dependency_overrides.pop(get_db, None)
    for s in abiertas:
        s.close()


def test_35_el_403_de_ya_enviada_no_deja_la_fila_bloqueada(client, env, db, sesion_que_sigue_abierta):
    setup_guests(client, env)
    inv = send_all(client, env, db)[LOPEZ]
    assert authorize(client, env, inv.id, "INVITATION").status_code == 200
    assert authorize(client, env, inv.id, "INVITATION").status_code == 403
    with engine.begin() as other:
        other.execute(text("SET LOCAL lock_timeout = '1s'"))
        got = other.execute(text("SELECT id FROM invitations WHERE id = :i FOR UPDATE"), {"i": inv.id}).scalar()
    assert got == inv.id
