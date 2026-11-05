"""API para las pruebas E2E (DEC: base propia, creada y limpiada en cada corrida).

Recrea la base `salon_e2e`, aplica las migraciones, carga el seed y levanta la API.
Lo arranca Playwright (apps/web/playwright.config.ts); no toca la base de desarrollo.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADMIN_URL = os.environ.get("E2E_ADMIN_DATABASE_URL", "postgresql+psycopg://salon:salon@127.0.0.1:5433/postgres")
E2E_DB = "salon_e2e"
os.environ["DATABASE_URL"] = ADMIN_URL.rsplit("/", 1)[0] + f"/{E2E_DB}"
os.environ.setdefault("JWT_SECRET", "clave-solo-para-pruebas-e2e-0123456789")
sys.path.insert(0, str(ROOT))

# Sprint 5: la IA usa el stack de docker-compose (S3, Redis y ai-pipeline con GPU) con la configuración local del .env.
# ai-pipeline (en Docker) le reporta a esta API por host.docker.internal. Sin ese stack, las fotos quedan en FAILED.
ENV_FILE = ROOT.parents[1] / ".env"
if ENV_FILE.exists():
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip())
PORT = int(os.environ.get("E2E_API_PORT", "8001"))
os.environ.update({
    "REDIS_URL": f"redis://:{os.environ.get('REDIS_PASSWORD', '')}@127.0.0.1:6379/0",
    "CORE_API_INTERNAL_URL": f"http://host.docker.internal:{PORT}",
    "AI_PIPELINE_URL": "http://127.0.0.1:8002",
    "S3_ENDPOINT": "http://127.0.0.1:8333",
    "S3_PIPELINE_ENDPOINT": "http://storage:8333",
    "S3_PUBLIC_ENDPOINT": "http://localhost:8333",
})

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402


def recreate_database() -> None:
    with create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT").connect() as conn:
        conn.execute(text(f"DROP DATABASE IF EXISTS {E2E_DB} WITH (FORCE)"))
        conn.execute(text(f"CREATE DATABASE {E2E_DB}"))


if __name__ == "__main__":
    recreate_database()
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    command.upgrade(cfg, "head")

    from app import seed  # noqa: E402  (después de fijar DATABASE_URL)

    seed.run()

    import uvicorn  # noqa: E402

    uvicorn.run("app.main:app", host="127.0.0.1", port=PORT)
