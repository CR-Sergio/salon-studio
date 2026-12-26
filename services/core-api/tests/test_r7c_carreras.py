"""Ronda 7: dos operaciones a la vez en la IA. Un render pedido dos veces cobra un solo cupo (P-32; SRS §2.4) y probar la conexión
vieja del modelo de lenguaje no aprueba la nueva (P-40)."""
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import modules
from app.db import SessionLocal
from app.main import app
from app.models import Tenant
from app.routers import whatsapp
from tests.test_ai_admin import API_KEY, P, owner  # noqa: F401
from tests.test_photos import salon  # noqa: F401
from tests.test_renders import lista, pedir, usage  # noqa: F401

CONNECTION = {"url": "https://llm.example/v1", "model": "qwen", "api_key": API_KEY}


def _both_waiting():
    waiting = text("SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock'")
    for _ in range(200):
        with SessionLocal() as s:
            if s.scalar(waiting) == 2:
                return
        time.sleep(0.05)
    pytest.fail("las dos peticiones no llegaron a esperar a la empresa")


@pytest.mark.parametrize("limit", [None, 1])
def test_el_mismo_render_pedido_dos_veces_a_la_vez_es_uno_y_cobra_un_cupo(lista, queue, db, limit):  # noqa: F811
    tenant_id = lista["salon"]["tenant"]
    db.get(Tenant, tenant_id).max_renders_month = limit
    db.commit()
    modules.lock_tenant(db, tenant_id)
    with ThreadPoolExecutor(2) as pool:
        asked = [pool.submit(pedir, TestClient(app), lista, "silla") for _ in range(2)]
        try:
            _both_waiting()
        finally:
            db.commit()
        replies = [a.result(timeout=30) for a in asked]
    assert [r.status_code for r in replies] == [202, 202], [r.text for r in replies]
    assert len({r.json()["id"] for r in replies}) == 1
    assert usage(db, tenant_id) == 1 and len([j for j in queue if j["kind"] == "RENDER_PREVIEW"]) == 1


@pytest.mark.parametrize("provider", ["CLOUD", "LOCAL"])
@pytest.mark.parametrize("old_ok", [True, False])
def test_probar_la_conexion_vieja_no_aprueba_la_nueva(client, owner, monkeypatch, provider, old_ok):  # noqa: F811
    assert client.put(f"{P}/llm/cloud", json=CONNECTION, headers=owner).status_code == 200

    def change_connection_meanwhile(*args, **kwargs):
        assert client.put(f"{P}/llm/cloud", json={**CONNECTION, "model": "otro"}, headers=owner).status_code == 200
        return httpx.Response(200, json={"ok": old_ok, "detail": "resultado de la conexión vieja"})

    monkeypatch.setattr(whatsapp, "_signed_post", change_connection_meanwhile)
    r = client.post(f"{P}/llm/test", json={"provider": provider}, headers=owner)
    assert r.status_code == (409 if provider == "CLOUD" else 200), r.text
    saved = client.get(P, headers=owner).json()["llm"]
    assert (saved["cloud_model"], saved["last_test_ok"], saved["last_test_detail"]) == ("otro", None, None)
    assert client.put(f"{P}/llm/active", json={"provider": "CLOUD"}, headers=owner).status_code == 409
