"""Issue #109 (SRS §2.4, cola de la GPU): un trabajo que truena queda FAILED (o usa el respaldo) y la cola sigue."""
import threading

import httpx
import pytest

from app import providers, worker
from tests.conftest import encrypt, message

LLAVE = "rpa_SECRETA123"


class Respaldo:
    def __init__(self, config):
        pass

    def run(self, kind, payload, progress=None):
        return {"ok": True}


def runpod_responde(monkeypatch, respuesta: httpx.Response):
    class RunPodSimulado(providers.RunPodProvider):
        def __init__(self, config):
            super().__init__(config, transport=httpx.MockTransport(lambda r: respuesta))

    monkeypatch.setattr(providers, "PROVIDERS", {"CLOUD_RUNPOD": RunPodSimulado, "LOCAL": Respaldo})


def runpod(llave=LLAVE) -> dict:
    return {"name": "CLOUD_RUNPOD", "credentials": encrypt({"api_key": llave, "endpoint_id": "ep123"})}


@pytest.mark.parametrize("respuesta", [
    httpx.Response(200, json={}),
    httpx.Response(200, json=[]),
    httpx.Response(200, text="<html>mantenimiento</html>"),
])
def test_respuesta_rara_queda_failed(monkeypatch, reports, respuesta):
    runpod_responde(monkeypatch, respuesta)
    worker.handle(message(provider=runpod()))
    assert [r["status"] for r in reports] == ["RUNNING", "FAILED"]
    assert reports[-1]["error"]


def test_respuesta_rara_usa_el_respaldo(monkeypatch, reports):
    runpod_responde(monkeypatch, httpx.Response(200, json={}))
    worker.handle(message(provider=runpod(), fallback={"name": "LOCAL", "credentials": None}))
    assert reports[-1]["status"] == "DONE" and reports[-1]["result"]["fallback_used"] is True


def test_llave_con_comilla_tipografica_queda_failed_sin_filtrar_la_llave(monkeypatch, reports, caplog):
    runpod_responde(monkeypatch, httpx.Response(200, json={"id": "x"}))
    worker.handle(message(provider=runpod(LLAVE + "\u2019")))
    assert reports[-1]["status"] == "FAILED" and "caracteres no válidos" in reports[-1]["error"]
    assert LLAVE not in reports[-1]["error"] and LLAVE not in caplog.text


def test_una_excepcion_inesperada_se_registra_sin_la_llave(monkeypatch, reports, caplog):
    class Truena(Respaldo):
        def run(self, kind, payload, progress=None):
            raise RuntimeError(f"Illegal header value b'Bearer {LLAVE}'")

    monkeypatch.setattr(providers, "PROVIDERS", {"LOCAL": Truena})
    worker.handle(message())
    assert reports[-1]["status"] == "FAILED"
    assert "RuntimeError" in caplog.text
    assert LLAVE not in caplog.text and LLAVE not in reports[-1]["error"]


def test_la_cola_sigue_si_un_trabajo_truena_fuera_del_proveedor(monkeypatch, caplog):
    stop = threading.Event()
    cola = [b"primero", b"segundo"]
    atendidos = []

    class Cola:
        def blpop(self, name, timeout):
            if not cola:
                stop.set()
                return None
            return name, cola.pop(0)

    def handle(raw):
        if raw == b"primero":
            raise RuntimeError(f"Bearer {LLAVE}")
        atendidos.append(raw)

    monkeypatch.setattr("redis.Redis.from_url", lambda *a, **k: Cola())
    monkeypatch.setattr(worker, "handle", handle)
    worker.loop(stop)
    assert atendidos == [b"segundo"]
    assert "RuntimeError" in caplog.text and LLAVE not in caplog.text
