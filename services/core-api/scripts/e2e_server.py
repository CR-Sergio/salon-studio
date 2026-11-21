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


FIXTURE = ROOT.parents[1] / "apps" / "web" / "e2e" / "fixtures" / "salon-vacio.jpg"
A05_CLASSES = {  # misma forma que el resultado del pre-proceso (A09 dibuja la leyenda con color y confianza)
    name: {"id": cid, "color": rgb, "count": 1, "max_score": 0.8, "area_pct": 10.0, "protected": name == "fondo"}
    for name, cid, rgb in (("mantel", 6, [250, 204, 21]), ("silla", 3, [231, 111, 81]), ("vajilla", 7, [56, 189, 248]),
                           ("mesa", 1, [233, 196, 106]), ("fondo", 8, [100, 116, 139]))}


def _jpeg(tint: tuple[int, int, int] | None = None) -> bytes:
    import io

    from PIL import Image

    img = Image.open(FIXTURE).convert("RGB")
    if tint:
        img = Image.blend(img, Image.new("RGB", img.size, tint), 0.35)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=80)
    return buf.getvalue()


def seed_a05() -> None:
    """Plan Fase 2 Sprint 7 · E2E de A05: una foto de MESAS ya pre-procesada (READY) en cada recinto de Mariana, para que
    cualquier cotización (la de C01 es del Salón Gran Imperial) se ambiente sin cambiar de recinto."""
    import uuid

    from sqlalchemy import select

    from app import storage
    from app.db import SessionLocal
    from app.models import AiJob, AiJobKind, AiJobStatus, AiProvider, AreaType, Location, LocationPhoto, PhotoStatus, User

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == "mariana@salon-studio.example"))
        for loc in db.scalars(select(Location).where(Location.tenant_id == user.tenant_id).order_by(Location.name)):
            photo = LocationPhoto(id=uuid.uuid4(), tenant_id=user.tenant_id, location_id=loc.id, area_type=AreaType.MESAS,
                                  label="Cámara E2E · Mesas", raw_photo_url="", status=PhotoStatus.READY, masks_version=1)
            base = f"tenants/{user.tenant_id}/locations/{loc.id}/photos/{photo.id}"
            photo.raw_photo_url, photo.depth_map_url, photo.segmentation_url = (storage.uri(f"{base}/{n}") for n in ("raw.jpg", "depth.png", "segmentation.png"))
            try:
                storage.put(f"{base}/raw.jpg", _jpeg(), "image/jpeg")
            except Exception:
                print("E2E: almacenamiento no disponible; A05 se prueba sin imágenes")
            db.add(photo)
            db.add(AiJob(tenant_id=user.tenant_id, kind=AiJobKind.PREPROCESS, provider=AiProvider.LOCAL, ref_id=photo.id, status=AiJobStatus.DONE,
                         result={"classes": A05_CLASSES, "searched": list(A05_CLASSES)}))
        db.commit()


def install_fake_render() -> None:
    """Pipeline falso para A05 (Plan Fase 2 Sprint 7): los renders y embeddings responden en ~1 s con una imagen fija
    y con avance; el pre-proceso sigue yendo a la cola real (lo usa la prueba de fotos con la GPU)."""
    import json
    import threading
    import time

    import httpx

    from app import ai, storage

    real_push = ai.push

    def fake(raw: bytes) -> None:
        job = json.loads(json.loads(raw)["body"])
        if job["kind"] not in ("RENDER_PREVIEW", "RENDER_HIGH", "EMBED_ITEM"):
            return real_push(raw)
        threading.Thread(target=_answer, args=(job,), daemon=True).start()

    def report(job: dict, **body) -> None:
        data = json.dumps({"job_id": job["job_id"], **body}).encode()
        for _ in range(20):  # el trabajo se encola antes del commit de la petición: se reintenta hasta verlo
            r = httpx.post(f"http://127.0.0.1:{PORT}/api/v1/internal/ai-jobs/{job['job_id']}/result", content=data,
                           headers={"X-Signature": ai.sign(data)}, timeout=10)
            if r.status_code != 404:
                return
            time.sleep(0.25)

    def _answer(job: dict) -> None:
        time.sleep(0.4)
        p = job["payload"]
        if job["kind"] == "EMBED_ITEM":
            return report(job, status="DONE", provider_used="LOCAL", duration_ms=50,
                          result={"embedding": [0.0] * 767 + [1.0], "texture_url": p["texture_url"], "color": "#8a5a32"})
        report(job, status="RUNNING")
        for pct in (35, 78):
            report(job, status="RUNNING", result={"progress": pct})
            time.sleep(0.4)
        key = f"tenants/{job['tenant_id']}/renders/{p['render_id']}"
        try:
            storage.put(f"{key}.jpg", _jpeg((190, 95, 60)), "image/jpeg")
            if job["kind"] == "RENDER_HIGH":
                storage.put(f"{key}-4k.jpg", _jpeg((190, 95, 60)), "image/jpeg")
        except Exception:
            pass
        report(job, status="DONE", provider_used="LOCAL", duration_ms=1200,
               result={"assignments": [], "warnings": [], "models_version": "e2e", "color_checks": []})

    ai.push = fake


if __name__ == "__main__":
    recreate_database()
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    command.upgrade(cfg, "head")

    from app import seed  # noqa: E402  (después de fijar DATABASE_URL)

    seed.run()
    if os.environ.get("E2E_FAKE_RENDER") == "1":
        seed_a05()
        install_fake_render()

    import uvicorn  # noqa: E402

    uvicorn.run("app.main:app", host="127.0.0.1", port=PORT)
