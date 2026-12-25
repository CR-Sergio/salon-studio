"""DECISIONES 06/11/2026: el panel muestra el estado de cada proveedor aunque RunPod conteste algo que no es JSON."""
import json

import httpx
from fastapi.testclient import TestClient

from app import envelope, main, providers
from tests.conftest import encrypt


def test_health_con_respuesta_que_no_es_json_marca_fuera_de_linea(monkeypatch):
    page = httpx.MockTransport(lambda req: httpx.Response(200, text="<html>Mantenimiento</html>"))
    monkeypatch.setattr(providers, "build", lambda entry: providers.RunPodProvider(providers.decrypt(entry["credentials"]), transport=page))
    raw = json.dumps({"providers": [{"name": "CLOUD_RUNPOD", "credentials": encrypt({"api_key": "rpa_PRUEBA", "endpoint_id": "ep123"})}]}).encode()

    r = TestClient(main.app, raise_server_exceptions=False).post("/internal/health", content=raw, headers={"X-Signature": envelope.sign(raw)})

    assert r.status_code == 200, r.text
    (status,) = r.json()["providers"]
    assert status["online"] is False and "RunPod" in status["error"]
