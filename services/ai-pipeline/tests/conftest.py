import json
import os
import time

# Valores SOLO de prueba (no son los del .env).
os.environ["INTERNAL_SECRET"] = "secreto-interno-solo-para-pruebas-0123456789"
os.environ["AI_CREDENTIALS_KEY"] = "q8U3t0QpSx7vJkL2m9NcY4rWbZ1aHfE6dGiOuTyRsPw="
os.environ.setdefault("AI_FAKE_MODELS", "1")
os.environ["AI_WORKER"] = "0"

import pytest  # noqa: E402
from cryptography.fernet import Fernet  # noqa: E402

from app import envelope  # noqa: E402


def encrypt(creds: dict) -> str:
    return Fernet(os.environ["AI_CREDENTIALS_KEY"].encode()).encrypt(json.dumps(creds).encode()).decode()


def message(kind="PREPROCESS", scope="TENANT", modules=("CORE", "AMBIENTACION_IA"), provider=None, fallback=None,
            payload=None, exp=None, job_id="11111111-1111-1111-1111-111111111111") -> bytes:
    """Mensaje como lo arma core-api (app/ai.py submit)."""
    body = json.dumps({
        "job_id": job_id, "kind": kind, "payload": payload or {}, "tenant_id": None, "modules": list(modules), "scope": scope,
        "provider": provider or {"name": "LOCAL", "credentials": None}, "fallback": fallback,
        "callback_url": f"http://core-api:8000/api/v1/internal/ai-jobs/{job_id}/result",
        "exp": exp or int(time.time()) + 60,
    }).encode()
    return json.dumps({"body": body.decode(), "signature": envelope.sign(body)}).encode()


@pytest.fixture
def reports(monkeypatch):
    """Lo que el worker le reporta a core-api, ya con la firma verificada."""
    from app import worker

    sent = []

    def post(url, content, headers, timeout):
        assert envelope.verify(content, headers["X-Signature"])
        sent.append({"url": url, **json.loads(content)})

        class R:
            def raise_for_status(self):
                pass
        return R()

    monkeypatch.setattr(worker.httpx, "post", post)
    return sent
