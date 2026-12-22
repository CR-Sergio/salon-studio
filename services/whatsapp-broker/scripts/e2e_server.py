"""Broker para las pruebas E2E (Playwright): base salon_e2e (la recrea el core-api de pruebas), cola en Redis db 2,
simulador encendido y LLM/embeddings falsos (E2E_FAKE_LLM). Lee las llaves del .env sin imprimirlas."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT.parents[1] / ".env"
if ENV_FILE.exists():
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip())
PORT = int(os.environ.get("E2E_BROKER_PORT", "8004"))
os.environ.update({
    "DATABASE_URL": "postgresql+psycopg://salon:salon@127.0.0.1:5433/salon_e2e",
    "REDIS_URL": f"redis://:{os.environ.get('REDIS_PASSWORD', '')}@127.0.0.1:6379/2",
    "CORE_API_INTERNAL_URL": os.environ.get("E2E_CORE_API_URL", "http://127.0.0.1:8001"),
    "WHATSAPP_SIMULATOR": "1", "E2E_FAKE_LLM": "1", "APP_ENV": "development",
    "MAINTENANCE_SECONDS": os.environ.get("MAINTENANCE_SECONDS", "3"),  # la encuesta de las recetas sale en segundos
})
sys.path.insert(0, str(ROOT))

import redis  # noqa: E402
import uvicorn  # noqa: E402

redis.Redis.from_url(os.environ["REDIS_URL"]).delete("wa:queue", "wa:dead")  # cola limpia en cada corrida
uvicorn.run("app.main:app", host="127.0.0.1", port=PORT)
