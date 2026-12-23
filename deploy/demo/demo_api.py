"""Core API de la demo privada: migra, siembra los datos de demo una sola vez y atiende con los renders simulados.

Reutiliza lo que ya usan las pruebas de interfaz (services/core-api/scripts/e2e_server.py), pero nunca borra la base.
"""
import os
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[2] / "services" / "core-api"
DEMO_ENV = dict(os.environ)  # e2e_server cambia estas variables al importarse; aquí manda start.sh
os.environ["E2E_API_PORT"] = "8000"
sys.path[:0] = [str(CORE), str(CORE / "scripts")]

import e2e_server  # noqa: E402

LOCAL_S3 = "http://127.0.0.1:8333"
os.environ.update(DEMO_ENV | {"S3_ENDPOINT": LOCAL_S3, "S3_PIPELINE_ENDPOINT": LOCAL_S3, "S3_PUBLIC_ENDPOINT": DEMO_ENV["WEB_PUBLIC_URL"]})
SEEDED = Path("/data/demo-sembrada")


def main() -> None:
    cfg = e2e_server.Config(str(CORE / "alembic.ini"))
    cfg.set_main_option("script_location", str(CORE / "alembic"))
    e2e_server.command.upgrade(cfg, "head")

    from app import seed

    if not SEEDED.exists():
        seed.DEV_PASSWORD = os.environ.get("DEMO_PASSWORD") or seed.DEV_PASSWORD
        seed.run()
        wait_for_storage()
        e2e_server.seed_a05()
        SEEDED.touch()
    e2e_server.install_fake_render()

    import uvicorn

    uvicorn.run("app.main:app", host="127.0.0.1", port=8000)


def wait_for_storage() -> None:
    import time

    from app import storage

    for _ in range(60):
        try:
            return storage.put("demo/listo.txt", b"ok", "text/plain")
        except Exception:
            time.sleep(1)
    raise RuntimeError("El almacenamiento de la demo no respondió")


if __name__ == "__main__":
    main()
