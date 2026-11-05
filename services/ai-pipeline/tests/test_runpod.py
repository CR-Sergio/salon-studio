"""Cliente de RunPod Serverless probado con simulaciones (DEC 06/11/2026: CLOUD_RUNPOD probado con mocks)."""
import httpx
import pytest

from app import providers
from app.providers import ProviderUnavailable, RunPodProvider
from runpod_handler import handler
from tests.conftest import encrypt

CREDS = {"api_key": "rpa_PRUEBA", "endpoint_id": "ep123"}


def runpod(states: list[dict], seen: list | None = None):
    """Simula la API de RunPod: /run devuelve un id y /status va dando los estados de la lista."""
    states = list(states)

    def handle(req: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(req)
        assert req.headers["Authorization"] == "Bearer rpa_PRUEBA"
        path = req.url.path
        if path == "/v2/ep123/run":
            return httpx.Response(200, json={"id": "job-1", "status": "IN_QUEUE"})
        if path == "/v2/ep123/status/job-1":
            return httpx.Response(200, json=states.pop(0))
        if path == "/v2/ep123/health":
            return httpx.Response(200, json={"workers": {"idle": 1, "running": 0}, "jobs": {"inQueue": 0}})
        if path == "/v2/ep123/cancel/job-1":
            return httpx.Response(200, json={})
        return httpx.Response(404)
    return httpx.MockTransport(handle)


def client(transport, **kw):
    return RunPodProvider(CREDS, transport=transport, poll_seconds=0, **kw)


def test_run_espera_hasta_completar():
    seen = []
    p = client(runpod([{"status": "IN_QUEUE"}, {"status": "IN_PROGRESS"}, {"status": "COMPLETED", "output": {"gpu": "L40S"}}], seen))
    assert p.run("TEST", {"credentials_version": 3}) == {"gpu": "L40S"}
    import json
    assert json.loads(seen[0].content) == {"input": {"kind": "TEST", "payload": {"credentials_version": 3}}}


@pytest.mark.parametrize("final", [{"status": "FAILED", "error": "OOM"}, {"status": "TIMED_OUT"},
                                   {"status": "COMPLETED", "output": {"error": "CUDA error"}}])
def test_fallas_del_worker(final):
    with pytest.raises(ProviderUnavailable):
        client(runpod([final])).run("PREPROCESS", {})


def test_llave_rechazada():
    with pytest.raises(ProviderUnavailable, match="401"):
        client(httpx.MockTransport(lambda r: httpx.Response(401))).run("TEST", {})


def test_sin_red():
    def boom(_):
        raise httpx.ConnectError("sin red")
    with pytest.raises(ProviderUnavailable, match="no responde"):
        client(httpx.MockTransport(boom)).health()


def test_tiempo_agotado_cancela():
    seen = []
    with pytest.raises(ProviderUnavailable, match="a tiempo"):
        client(runpod([{"status": "IN_QUEUE"}] * 5, seen), timeout_seconds=0).run("TEST", {})
    assert seen[-1].url.path.endswith("/cancel/job-1")


def test_health():
    h = client(runpod([])).health()
    assert h["online"] and h["warm_workers"] == 1


def test_faltan_credenciales():
    with pytest.raises(ProviderUnavailable, match="credenciales"):
        providers.build({"name": "CLOUD_RUNPOD", "credentials": None})


def test_credenciales_llegan_cifradas_y_se_descifran():
    assert providers.decrypt(encrypt(CREDS)) == CREDS
    from cryptography.fernet import Fernet
    otra = Fernet(Fernet.generate_key()).encrypt(b"{}").decode()
    with pytest.raises(ProviderUnavailable, match="descifrar"):
        providers.decrypt(otra)


def test_handler_de_runpod_corre_el_mismo_pipeline():
    out = handler({"input": {"kind": "TEST", "payload": {"credentials_version": 7}}})
    assert out["credentials_version"] == 7 and out["gpu"] == "FAKE"
    assert "error" in handler({"input": {"kind": "RENDER_HIGH", "payload": {}}})
