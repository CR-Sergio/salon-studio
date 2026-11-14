"""Pruebas del broker contra PostgreSQL + pgvector reales (base propia `salon_test_broker`), sin Redis ni Ollama:
cola en memoria, embeddings y LLM falsos, y el core-api reemplazado por funciones."""
import hashlib
import hmac
import json
import os
import re
import time
import uuid

os.environ.setdefault("INTERNAL_SECRET", "secreto-interno-solo-para-pruebas-0123456789")
os.environ.setdefault("AI_CREDENTIALS_KEY", "q8U3t0QpSx7vJkL2m9NcY4rWbZ1aHfE6dGiOuTyRsPw=")  # Fernet, solo pruebas
os.environ["WHATSAPP_SIMULATOR"] = "1"
os.environ["WA_WORKER"] = "0"
ADMIN_URL = os.environ.get("TEST_ADMIN_DATABASE_URL", "postgresql+psycopg://salon:salon@127.0.0.1:5433/postgres")
os.environ["DATABASE_URL"] = ADMIN_URL.rsplit("/", 1)[0] + "/salon_test_broker"

import pytest  # noqa: E402
from cryptography.fernet import Fernet  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, insert, text  # noqa: E402

from app import core_client  # noqa: E402
from app.db import channels, engine, md, templates  # noqa: E402
from app.main import app, state  # noqa: E402
from app.queue import MemoryQueue  # noqa: E402

DIM = 1024


@pytest.fixture(scope="session", autouse=True)
def database():
    admin = create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        if not conn.execute(text("SELECT 1 FROM pg_database WHERE datname = 'salon_test_broker'")).first():
            conn.execute(text("CREATE DATABASE salon_test_broker"))
    admin.dispose()
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        conn.execute(text("DROP SCHEMA IF EXISTS whatsapp CASCADE; CREATE SCHEMA whatsapp"))
    md.create_all(engine)
    yield


@pytest.fixture(autouse=True)
def clean():
    yield
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE " + ", ".join(t.fullname for t in md.sorted_tables)))


@pytest.fixture
def queue():
    return MemoryQueue()


@pytest.fixture
def client(queue):
    with TestClient(app) as c:
        state["queue"] = queue
        yield c


@pytest.fixture
def core(monkeypatch):
    """El core-api: autoriza todo, sin GPU ocupada y con la base de conocimiento que la prueba ponga."""
    calls = {"authorized": 0, "docs": {}, "blocked": None}

    def authorize(tenant_id, kind="COMMERCIAL"):
        if calls["blocked"]:
            raise core_client.SendBlocked(calls["blocked"])
        calls["authorized"] += 1

    monkeypatch.setattr(core_client, "authorize_send", authorize)
    monkeypatch.setattr(core_client, "knowledge", lambda tenant_id: calls["docs"].get(tenant_id, []))
    monkeypatch.setattr(core_client, "gpu_busy", lambda: False)
    return calls


def make_channel(provider="SIMULATOR", tenant_id=None, **creds) -> dict:
    row = {"id": uuid.uuid4(), "tenant_id": tenant_id or uuid.uuid4(), "provider": provider,
           "phone_number_id": f"{provider.lower()}-{uuid.uuid4().hex[:8]}", "waba_id": "123456", "enabled": True,
           "app_secret": "secreto-de-la-app-0123456789", "verify_token": "token-de-verificacion-0123", "access_token": "EAAG-prueba"}
    row.update(creds)
    enc = Fernet(os.environ["AI_CREDENTIALS_KEY"].encode()).encrypt(json.dumps(
        {k: row[k] for k in ("app_secret", "verify_token", "access_token")}).encode()).decode()
    with engine.begin() as conn:
        conn.execute(insert(channels).values(id=row["id"], tenant_id=row["tenant_id"], provider=provider, phone_number_id=row["phone_number_id"],
                                             waba_id=row["waba_id"], credentials_encrypted=enc, enabled=row["enabled"]))
        conn.execute(insert(templates).values(id=uuid.uuid4(), tenant_id=row["tenant_id"], channel_id=row["id"], name="hello_world",
                                              language="es_MX", category="UTILITY", status="APPROVED"))
    return row


@pytest.fixture
def channel():
    return make_channel()


def payload(channel: dict, text_body="Hola", msg_id=None, phone="5218112345678", statuses=None) -> bytes:
    value = {"messaging_product": "whatsapp", "metadata": {"phone_number_id": channel["phone_number_id"]},
             "contacts": [{"profile": {"name": "Ana"}, "wa_id": phone}],
             "messages": [] if statuses else [{"from": phone, "id": msg_id or f"wamid.{uuid.uuid4().hex}", "timestamp": str(int(time.time())),
                                               "type": "text", "text": {"body": text_body}}]}
    if statuses:
        value["statuses"] = statuses
    return json.dumps({"object": "whatsapp_business_account", "entry": [{"id": "1", "changes": [{"field": "messages", "value": value}]}]}).encode()


def sign(channel: dict, raw: bytes) -> str:
    return "sha256=" + hmac.new(channel["app_secret"].encode(), raw, hashlib.sha256).hexdigest()


def fake_embed(texts: list[str]) -> list[list[float]]:
    """Bolsa de palabras con hash: textos que comparten palabras quedan cerca (suficiente para probar el RAG)."""
    out = []
    for t in texts:
        v = [0.0] * DIM
        for w in re.findall(r"\w{4,}", t.lower()):
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % DIM] += 1.0
        out.append(v if any(v) else [1.0] + [0.0] * (DIM - 1))
    return out
