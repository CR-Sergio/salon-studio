"""Issue #119 · DECISIONES Q25: un almacén de imágenes colgado no deja esperando al bot, igual que uno caído."""
import socket
import time

import pytest

from app import storage
from app.models import Guest, RsvpStatus
from tests.test_sprint11 import LOPEZ, env, send_all, setup_guests, tap, without_pass  # noqa: F401

REAL_PUT = storage.put  # conftest la cambia por un almacén en memoria
BROKER_TIMEOUT_S = 15  # whatsapp-broker core_client: lo que espera la respuesta del toque


@pytest.fixture
def s3_hung(monkeypatch):
    server = socket.create_server(("127.0.0.1", 0))  # acepta la conexión y nunca contesta
    monkeypatch.setattr(storage, "S3_ENDPOINT", f"http://127.0.0.1:{server.getsockname()[1]}")
    monkeypatch.setattr(storage, "put", REAL_PUT)
    monkeypatch.setenv("S3_ACCESS_KEY", "prueba")
    monkeypatch.setenv("S3_SECRET_KEY", "prueba")
    yield
    server.close()


def test_el_toque_con_s3_colgado_contesta_antes_de_que_el_broker_se_canse(client, env, db, s3_hung):
    setup_guests(client, env)
    inv = send_all(client, env, db)[LOPEZ]
    started = time.monotonic()
    r = tap(client, env, LOPEZ, f"rsvp:plato:{inv.id}:RES")
    assert time.monotonic() - started < BROKER_TIMEOUT_S
    assert r.status_code == 200, r.text
    db.expire_all()
    assert db.get(Guest, inv.guest_id).rsvp_status == RsvpStatus.CONFIRMED
    assert without_pass(client, env) == ["Familia López"]
