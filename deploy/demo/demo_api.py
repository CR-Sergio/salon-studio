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
SEED_LABEL, DEMO_LABEL = "Cámara E2E · Mesas", "Vista principal · Mesas"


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
    finish_photos()
    e2e_server.install_fake_render()

    import threading

    import demo_samples
    import demo_totp
    import uvicorn

    from app.main import app

    demo_totp.install(app)

    threading.Thread(target=demo_samples.keep_ready, daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=8000)


def finish_photos() -> None:
    """Sin GPU no hay pre-proceso: las fotos de la siembra reciben sus vistas derivadas (simuladas con la misma foto) y un
    nombre presentable. Se repite en cada arranque para corregir también los datos ya sembrados."""
    import io

    from PIL import Image
    from sqlalchemy import select

    from app import storage
    from app.db import SessionLocal
    from app.models import LocationPhoto

    wait_for_storage()
    photo_jpg = e2e_server._jpeg()
    img = Image.open(io.BytesIO(photo_jpg))

    def png(image) -> bytes:
        buf = io.BytesIO()
        image.save(buf, "PNG")
        return buf.getvalue()

    depth, classes = png(img.convert("L")), png(Image.new("L", img.size, e2e_server.A05_CLASSES["fondo"]["id"]))
    with SessionLocal() as db:
        for photo in db.scalars(select(LocationPhoto).where(LocationPhoto.label.in_([SEED_LABEL, DEMO_LABEL]))):
            photo.label = DEMO_LABEL
            base = storage.key_of(photo.raw_photo_url).rsplit("/", 1)[0]
            for name, data, kind in (("overlay.jpg", photo_jpg, "image/jpeg"), ("depth.png", depth, "image/png"),
                                     ("depth_preview.png", depth, "image/png"), ("segmentation.png", classes, "image/png")):
                storage.put(f"{base}/{name}", data, kind)
        db.commit()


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
