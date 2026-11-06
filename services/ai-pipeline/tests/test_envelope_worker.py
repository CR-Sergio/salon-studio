"""Firma, capa 3 de módulos, respaldo automático y reportes a core-api (DEC 06/11/2026)."""
import json
import time

import pytest

from app import envelope, providers, worker
from tests.conftest import message


def test_mensaje_valido_se_abre():
    assert envelope.open_message(message())["kind"] == "PREPROCESS"


@pytest.mark.parametrize("raw, code", [
    (b"no es json", "BAD_MESSAGE"),
    (json.dumps({"body": "{}", "signature": "00"}).encode(), "BAD_SIGNATURE"),
    (message(exp=int(time.time()) - 1), "EXPIRED"),
    (message(modules=("CORE",)), "MODULE_NOT_ENABLED"),  # capa 3: sin AMBIENTACION_IA no corre aunque venga firmado
    (message(scope="PLATFORM"), "MODULE_NOT_ENABLED"),
    (message(kind="TEST", scope="TENANT"), "FORBIDDEN"),
    (message(kind="BORRAR_TODO"), "UNKNOWN_KIND"),
])
def test_rechazos(raw, code):
    with pytest.raises(envelope.Rejected) as e:
        envelope.open_message(raw)
    assert e.value.code == code


def test_firma_alterada_no_pasa():
    m = json.loads(message())
    m["body"] = m["body"].replace("AMBIENTACION_IA", "AMBIENTACION_IA\", \"X")
    with pytest.raises(envelope.Rejected):
        envelope.open_message(json.dumps(m).encode())


class Falla:
    def __init__(self, config):
        pass

    def run(self, kind, payload):
        raise providers.ProviderUnavailable("GPU apagada")


class Funciona:
    def __init__(self, config):
        self.config = config

    def run(self, kind, payload):
        return {"ok": True, "api_key_vista": self.config.get("api_key")}


def test_respaldo_automatico(monkeypatch, reports):
    from tests.conftest import encrypt

    monkeypatch.setattr(providers, "PROVIDERS", {"LOCAL": Falla, "CLOUD_RUNPOD": Funciona})
    worker.handle(message(fallback={"name": "CLOUD_RUNPOD", "credentials": encrypt({"api_key": "k", "endpoint_id": "e"})}))
    assert [r["status"] for r in reports] == ["RUNNING", "DONE"]
    done = reports[-1]
    assert done["provider_used"] == "CLOUD_RUNPOD" and done["result"]["fallback_used"] is True
    assert done["result"]["api_key_vista"] == "k"  # descifró las credenciales que llegaron cifradas
    assert done["job_id"] == "11111111-1111-1111-1111-111111111111"  # dentro de lo firmado


def test_sin_respaldo_falla_con_el_error(monkeypatch, reports):
    monkeypatch.setattr(providers, "PROVIDERS", {"LOCAL": Falla, "CLOUD_RUNPOD": Funciona})
    worker.handle(message())
    assert reports[-1]["status"] == "FAILED" and "GPU apagada" in reports[-1]["error"]


def test_sin_modulo_se_reporta_fallido_y_no_corre(monkeypatch, reports):
    corrio = []
    monkeypatch.setattr(providers, "PROVIDERS", {"LOCAL": type("X", (Funciona,), {"run": lambda s, k, p: corrio.append(1)})})
    worker.handle(message(modules=("CORE",)))
    assert not corrio and reports == [{"url": reports[0]["url"], "job_id": "11111111-1111-1111-1111-111111111111",
                                       "status": "FAILED", "error": "MODULE_NOT_ENABLED: El tenant no tiene el módulo AMBIENTACION_IA"}]


def test_firma_invalida_ni_se_reporta(reports):
    worker.handle(json.dumps({"body": json.loads(message())["body"], "signature": "x" * 64}).encode())
    assert reports == []


def test_alta_calidad_aun_no_existe(reports):
    worker.handle(message(kind="RENDER_HIGH"))
    assert reports[-1]["status"] == "FAILED" and "Sprint 7" in reports[-1]["error"]
