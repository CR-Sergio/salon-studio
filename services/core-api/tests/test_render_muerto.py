"""Issue #108 · un trabajo de IA que nunca contesta se da por fallido al vencer su vigencia (JOB_TTL_SECONDS): no bloquea
la combinación ni retiene el cupo, y su resultado tardío ya no entra. SRS §2.4 · P-25, P-32."""
import uuid
from datetime import timedelta

from sqlalchemy import update

from app import ai, clock
from app.models import AiJob, AIRenderCache
from tests.conftest import callback
from tests.test_photos import photo_bytes, salon, upload  # noqa: F401  (fixture)
from tests.test_renders import last_render, lista, pedir, usage  # noqa: F401  (fixtures)


def envejecer(db, ref_id, seconds):
    then = clock.now_utc() - timedelta(seconds=seconds)
    for model, column in ((AiJob, AiJob.ref_id), (AIRenderCache, AIRenderCache.id)):
        db.execute(update(model).where(column == uuid.UUID(ref_id)).values(created_at=then))
    db.commit()


def test_render_sin_respuesta_se_vuelve_a_pedir(client, lista, queue, db):  # noqa: F811
    h = lista["salon"]["sales"]
    first = pedir(client, lista, "silla").json()
    old_job = last_render(queue)["job_id"]
    callback(client, old_job, status="RUNNING")

    envejecer(db, first["id"], ai.JOB_TTL_SECONDS - 60)
    assert pedir(client, lista, "silla").json()["id"] == first["id"]  # todavía vigente: se espera

    envejecer(db, first["id"], ai.JOB_TTL_SECONDS + 60)
    again = pedir(client, lista, "silla")
    assert again.status_code == 202 and again.json()["id"] != first["id"]
    assert last_render(queue)["payload"]["render_id"] == again.json()["id"]
    assert usage(db, lista["salon"]["tenant"]) == 1  # el muerto devolvió su cupo

    late = callback(client, old_job, status="DONE", provider_used="LOCAL", duration_ms=1000, result={})
    assert late.status_code == 409
    assert client.get(f"/api/v1/ai/renders/{first['id']}", headers=h).json()["status"] == "FAILED"
    assert client.get(f"/api/v1/ai/renders/{again.json()['id']}", headers=h).json()["status"] == "QUEUED"


def test_foto_sin_respuesta_deja_de_decir_procesando(client, salon, queue, db):  # noqa: F811
    photo = upload(client, salon, photo_bytes()).json()
    job_id = queue[-1]["job_id"]
    url = f"/api/v1/locations/{photo['location_id']}/photos"
    assert client.get(url, headers=salon["sales"]).json()[0]["status"] == "PROCESSING"

    envejecer(db, photo["id"], ai.JOB_TTL_SECONDS + 60)
    assert client.get(url, headers=salon["sales"]).json()[0]["status"] == "FAILED"
    assert callback(client, job_id, status="DONE", provider_used="LOCAL", duration_ms=1000, result={}).status_code == 409
    assert client.get(url, headers=salon["sales"]).json()[0]["status"] == "FAILED"
