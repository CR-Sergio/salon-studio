"""Fotos base por zona · SRS §5 POST /locations/{id}/photos · Plan Fase 2 Sprint 5 · DEC P-27, P-28, P-29, P-30 (+HEIC)."""
import io
import uuid

import pytest
from PIL import Image
from sqlalchemy import select

from app import ai, images
from app.models import AIRenderCache, Lead, LocationPhoto, Quotation, Tenant, UserRole
from tests.conftest import callback


def photo_bytes(size=(1600, 1200), fmt="JPEG", exif=None) -> bytes:
    buf = io.BytesIO()
    kw = {"exif": exif} if exif is not None else {}
    Image.new("RGB", size, (150, 120, 90)).save(buf, fmt, **kw)
    return buf.getvalue()


def exif_con_gps_y_rotada() -> Image.Exif:
    ex = Image.Exif()
    ex[0x0112] = 6  # orientación: girada 90°
    ex[0x010F] = "MarcaDelTelefono"
    ex.get_ifd(0x8825)[2] = (19.0, 25.0, 42.0)  # GPSLatitude
    return ex


@pytest.fixture
def salon(client, make_user, db):
    admin, h_admin = make_user(role=UserRole.ADMIN)
    _, h_sales = make_user(role=UserRole.SALES, tenant=db.get(Tenant, admin.tenant_id))
    _, h_host = make_user(role=UserRole.HOST, tenant=db.get(Tenant, admin.tenant_id))
    loc = client.post("/api/v1/locations", json={"name": "Salón Gran Imperial"}, headers=h_admin).json()
    return {"admin": h_admin, "sales": h_sales, "host": h_host, "loc": loc["id"], "tenant": admin.tenant_id}


def upload(client, salon, data, who="sales", area="MESAS", name="foto.jpg", label=None):
    form = {"area_type": area, **({"label": label} if label else {})}
    return client.post(f"/api/v1/locations/{salon['loc']}/photos", headers=salon[who], data=form, files={"file": (name, data)})


def test_sube_normaliza_y_encola_el_preproceso(client, salon, queue, bucket):
    r = upload(client, salon, photo_bytes(exif=exif_con_gps_y_rotada()), label="Cámara: Perspectiva Central 01")
    assert r.status_code == 201, r.text
    p = r.json()
    assert (p["status"], p["area_type"], p["label"]) == ("PROCESSING", "MESAS", "Cámara: Perspectiva Central 01")
    assert p["depth_preview_url"] is None and p["photo_url"].startswith("https://public.s3/get/tenants/")
    raw_key = next(k for k in bucket if k.endswith("/raw.jpg"))
    assert raw_key == f"tenants/{salon['tenant']}/locations/{salon['loc']}/photos/{p['id']}/raw.jpg"
    data, ct = bucket[raw_key]
    img = Image.open(io.BytesIO(data))
    assert ct == "image/jpeg" and img.format == "JPEG"
    assert img.size == (1200, 1600)  # se aplicó la orientación del EXIF
    assert len(img.getexif()) == 0 and b"MarcaDelTelefono" not in data  # sin metadatos: se fue el GPS (P-30)
    job = queue[-1]
    assert (job["kind"], job["scope"], job["tenant_id"]) == ("PREPROCESS", "TENANT", str(salon["tenant"]))
    assert "AMBIENTACION_IA" in job["modules"]  # capa 3: ai-pipeline lo vuelve a revisar
    assert job["payload"]["source_url"] == f"https://pipeline.s3/get/{raw_key}"
    assert set(job["payload"]["uploads"]) == {"depth", "depth_preview", "segmentation", "overlay"}
    assert all(u.startswith("https://pipeline.s3/put/") for u in job["payload"]["uploads"].values())


def test_heic_se_convierte_al_subir(client, salon, queue, bucket):
    from pillow_heif import register_heif_opener

    register_heif_opener()
    r = upload(client, salon, photo_bytes(fmt="HEIF"), area="JARDIN", name="IMG_0001.HEIC")  # P-28: JARDIN
    assert r.status_code == 201, r.text
    assert r.json()["area_type"] == "JARDIN"
    data, _ = next(v for k, v in bucket.items() if k.endswith("/raw.jpg"))
    assert Image.open(io.BytesIO(data)).format == "JPEG"


@pytest.mark.parametrize("data, code, msg", [
    (photo_bytes(size=(1600, 900)), 422, "lado corto"),
    (photo_bytes(fmt="GIF"), 422, "Formato no aceptado"),
    (b"esto no es una imagen", 422, "no es una imagen"),
    (b"\xff\xd8\xff" + b"0" * (images.MAX_BYTES + 1), 413, "25 MB"),
    (photo_bytes(size=(10000, 6000), fmt="PNG"), 422, "megapixeles"),  # 60 MP: se rechaza sin decodificarla
])
def test_validacion_del_archivo(client, salon, queue, bucket, data, code, msg):
    r = upload(client, salon, data)
    assert r.status_code == code and msg in r.json()["detail"]
    assert not bucket and not queue


def test_preproceso_terminado_y_fallido(client, salon, queue, db):
    a = upload(client, salon, photo_bytes()).json()
    job_a = queue[-1]["job_id"]
    b = upload(client, salon, photo_bytes(), area="PISTA").json()
    job_b = queue[-1]["job_id"]
    dets = [{"label": "mesa", "score": 0.81, "box": [1, 2, 3, 4], "area_pct": 12.5}]
    assert callback(client, job_a, status="RUNNING").status_code == 200
    assert callback(client, job_a, status="DONE", provider_used="LOCAL", duration_ms=5200, result={"detections": dets}).status_code == 200
    callback(client, job_b, status="FAILED", provider_used="LOCAL", error="CUDA out of memory")
    photos = {p["id"]: p for p in client.get(f"/api/v1/locations/{salon['loc']}/photos", headers=salon["sales"]).json()}
    ok, bad = photos[a["id"]], photos[b["id"]]
    assert ok["status"] == "READY" and ok["detections"] == dets
    assert ok["depth_preview_url"].endswith("/depth_preview.png") and ok["overlay_url"].endswith("/overlay.jpg")
    row = db.get(LocationPhoto, uuid.UUID(a["id"]))
    assert row.depth_map_url.endswith("/depth.png") and row.segmentation_url.endswith("/segmentation.png")  # SRS §4 + P-27
    assert bad["status"] == "FAILED" and bad["error"] and "CUDA" not in bad["error"]  # mensaje para el usuario, no el técnico


def test_cola_caida_deja_la_foto_fallida(client, salon, monkeypatch):
    def caida(_):
        raise ConnectionError("redis")
    monkeypatch.setattr(ai, "push", caida)
    assert upload(client, salon, photo_bytes()).json()["status"] == "FAILED"


def test_roles_y_aislamiento(client, salon, make_user, queue):
    assert upload(client, salon, photo_bytes(), who="host").status_code == 403  # P-29: suben ADMIN y SALES
    p = upload(client, salon, photo_bytes()).json()
    url = f"/api/v1/locations/{salon['loc']}/photos"
    assert client.delete(f"{url}/{p['id']}", headers=salon["sales"]).status_code == 403  # quitar: solo ADMIN
    _, h_otro = make_user(role=UserRole.ADMIN)  # otro salón
    assert client.get(url, headers=h_otro).status_code == 404
    assert client.post(url, headers=h_otro, data={"area_type": "MESAS"}, files={"file": ("f.jpg", photo_bytes())}).status_code == 404
    assert client.delete(f"{url}/{p['id']}", headers=h_otro).status_code == 404


def test_quitar_borra_o_archiva_si_ya_se_uso(client, salon, queue, bucket, db):
    url = f"/api/v1/locations/{salon['loc']}/photos"
    libre = upload(client, salon, photo_bytes()).json()
    usada = upload(client, salon, photo_bytes()).json()
    lead = Lead(tenant_id=salon["tenant"], first_name="Ana", phone="+525512345678")
    db.add(lead)
    db.flush()
    q = Quotation(tenant_id=salon["tenant"], lead_id=lead.id, quote_number="COT-9")
    db.add(q)
    db.flush()
    db.add(AIRenderCache(quotation_id=q.id, selected_items_json={"location_photo_id": usada["id"]}, tenant_id=salon["tenant"],
                         cache_key="k", lighting_preset="WARM", status="DONE"))
    db.commit()
    assert client.delete(f"{url}/{libre['id']}", headers=salon["admin"]).status_code == 204
    assert client.delete(f"{url}/{usada['id']}", headers=salon["admin"]).status_code == 204
    assert [p["id"] for p in client.get(url, headers=salon["admin"]).json()] == []
    assert db.get(LocationPhoto, uuid.UUID(libre["id"])) is None and not any(libre["id"] in k for k in bucket)
    db.expire_all()
    archivada = db.get(LocationPhoto, uuid.UUID(usada["id"]))
    assert archivada.archived_at is not None and any(usada["id"] in k for k in bucket)  # el render conserva su origen


def test_resultado_de_otro_tenant_no_toca_la_foto(client, salon, queue, db, make_user):
    p = upload(client, salon, photo_bytes()).json()
    otro, _ = make_user()
    job = ai.submit(db, ai.AiJobKind.PREPROCESS, {}, tenant_id=otro.tenant_id, ref_id=uuid.UUID(p["id"]))
    db.commit()
    callback(client, job.id, status="DONE", result={})
    assert db.scalar(select(LocationPhoto.status).where(LocationPhoto.id == uuid.UUID(p["id"]))).value == "PROCESSING"


def test_correccion_manual_y_version_de_mascaras(client, salon, queue):
    """DEC 06/11/2026: el ADMIN apaga una clase mal detectada y vuelve a procesar; la versión de las máscaras sube."""
    p = upload(client, salon, photo_bytes()).json()
    url = f"/api/v1/locations/{salon['loc']}/photos/{p['id']}/reprocess"
    assert queue[-1]["payload"]["area_type"] == "MESAS" and queue[-1]["payload"]["disabled_classes"] == []  # vocabulario de la zona
    assert client.post(url, json={"disabled_classes": []}, headers=salon["admin"]).status_code == 409  # todavía procesando
    callback(client, queue[-1]["job_id"], status="DONE", provider_used="LOCAL", duration_ms=9000,
             result={"searched": ["mesa", "silla", "piso", "fondo"], "protected": ["fondo"],
                     "classes": {"silla": {"max_score": 0.82, "count": 4}, "piso": {"max_score": 0.41, "count": 1}},
                     "detections": [{"label": "silla", "score": 0.82}]})
    photos = client.get(f"/api/v1/locations/{salon['loc']}/photos", headers=salon["admin"]).json()
    assert photos[0]["masks_version"] == 1 and photos[0]["classes"]["silla"]["max_score"] == 0.82
    assert photos[0]["protected"] == ["fondo"] and photos[0]["segmentation_url"].endswith("/segmentation.png")

    assert client.post(url, json={"disabled_classes": ["piso"]}, headers=salon["sales"]).status_code == 403  # solo ADMIN
    r = client.post(url, json={"disabled_classes": ["pista"]}, headers=salon["admin"])
    assert r.status_code == 422 and "pista" in r.json()["detail"]  # no es de la zona de mesas
    r = client.post(url, json={"disabled_classes": ["piso"]}, headers=salon["admin"])
    assert r.status_code == 202 and r.json()["status"] == "PROCESSING" and r.json()["disabled_classes"] == ["piso"]
    assert queue[-1]["payload"]["disabled_classes"] == ["piso"]
    callback(client, queue[-1]["job_id"], status="DONE", provider_used="LOCAL", duration_ms=8000,
             result={"searched": ["mesa", "silla", "fondo"], "classes": {}, "detections": []})
    photo = client.get(f"/api/v1/locations/{salon['loc']}/photos", headers=salon["admin"]).json()[0]
    assert photo["masks_version"] == 2 and photo["disabled_classes"] == ["piso"]
    # se puede volver a encender una clase apagada
    assert client.post(url, json={"disabled_classes": []}, headers=salon["admin"]).status_code == 202


def test_fotos_procesadas_con_el_formato_anterior(client, salon, queue):
    p = upload(client, salon, photo_bytes()).json()
    callback(client, queue[-1]["job_id"], status="DONE", result={"classes": {"mesa": 1, "piso": 2}, "detections": []})
    photo = client.get(f"/api/v1/locations/{salon['loc']}/photos", headers=salon["admin"]).json()[0]
    assert photo["id"] == p["id"] and photo["status"] == "READY" and photo["classes"] == {}


def test_mesa_montada_recomienda_la_foto_vacia(client, salon, queue):
    """DEC 06/11/2026: fotos base VACÍAS como estándar; una de Mesas con vajilla detectada se marca."""
    cls = {"id": 7, "color": [56, 189, 248], "count": 12, "max_score": 0.6, "area_pct": 4.0, "protected": False}
    montada = upload(client, salon, photo_bytes()).json()
    callback(client, queue[-1]["job_id"], status="DONE", provider_used="LOCAL", duration_ms=1, result={"classes": {"vajilla": cls}})
    vacia = upload(client, salon, photo_bytes()).json()
    callback(client, queue[-1]["job_id"], status="DONE", provider_used="LOCAL", duration_ms=1, result={"classes": {"mesa": {**cls, "id": 1}}})
    fotos = {p["id"]: p for p in client.get(f"/api/v1/locations/{salon['loc']}/photos", headers=salon["sales"]).json()}
    assert fotos[montada["id"]]["set_table"] is True and fotos[vacia["id"]]["set_table"] is False
