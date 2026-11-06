"""Sprints 6 y 7 · POST /api/v1/ai/render-decoration (SRS §5) con caché, cuota, avisos por insumo y aislamiento; alta
calidad con avance, centros de mesa (P-35), adjuntar a la cotización e impacto en la cotización (SRS §2.4)."""
import uuid

import pytest
from sqlalchemy import func, select

from app.models import DecorationCatalog, Tenant, UsageEvent, UsageKind, UserRole
from app.routers import renders
from tests.conftest import callback
from tests.test_leads import NEW_LEAD
from tests.test_photos import photo_bytes, salon, upload  # noqa: F401  (fixture)

R = "/api/v1/ai/render-decoration"
CLASSES = {"silla": {"id": 3, "protected": False}, "mesa": {"id": 1, "protected": False}, "fondo": {"id": 8, "protected": True}}


def item(client, salon, category, name, texture=None):  # noqa: F811
    body = {"category": category, "item_name": name, "unit_price": "100.00", "sku": f"SKU-{uuid.uuid4().hex[:8]}", "charge_unit": "POR_PIEZA",
            **({"texture_sample_url": texture} if texture else {})}
    r = client.post("/api/v1/catalog/items", json=body, headers=salon["admin"])
    assert r.status_code == 201, r.text
    return r.json()["id"]


@pytest.fixture
def lista(client, salon, queue, monkeypatch):  # noqa: F811
    """Foto READY (con silla, mesa y fondo) e insumos de cada caso."""
    monkeypatch.setattr(renders, "WAIT_SECONDS", 0)
    photo = upload(client, salon, photo_bytes()).json()
    callback(client, queue[-1]["job_id"], status="DONE", provider_used="LOCAL", duration_ms=9000, result={"classes": CLASSES, "searched": list(CLASSES)})
    ids = {
        "silla": item(client, salon, "SILLERIA_MOBILIARIO", "Silla Tiffany Dorada", "https://texturas.example/tiffany.jpg"),
        "mantel": item(client, salon, "MANTELERIA_TEXTILES", "Mantel Velvet Terracota", "https://texturas.example/terracota.jpg"),
        "plato": item(client, salon, "VAJILLA_CRISTALERIA", "Plato filo dorado"),
        "menu": item(client, salon, "BANQUETE", "Menú de gala"),
        "flores": item(client, salon, "DISENO_FLORAL", "Centro de mesa Imperial", "https://texturas.example/flores.jpg"),
    }
    return {"photo": photo["id"], **ids, "salon": salon}


def pedir(client, lista, *keys, light="WARM", who="sales", **extra):
    body = {"location_photo_id": lista["photo"], "selected_decoration_ids": [lista[k] for k in keys], "lighting_preset": light, **extra}
    return client.post(R, json=body, headers=lista["salon"][who])


def last_render(queue, kind="RENDER_PREVIEW"):
    return next(j for j in reversed(queue) if j["kind"] == kind)


def usage(db, tenant_id):
    db.expire_all()
    return db.scalar(select(func.count()).select_from(UsageEvent).where(UsageEvent.tenant_id == tenant_id, UsageEvent.kind == UsageKind.RENDER))


def test_encola_con_avisos_claros_y_sin_inventar(client, lista, queue, db):
    r = pedir(client, lista, "silla", "mantel", "plato", "menu", "flores")
    assert r.status_code == 202, r.text  # P-25: no terminó en el tiempo de espera
    out = r.json()
    codes = {w["item_name"]: w["code"] for w in out["warnings"]}
    assert codes == {"Plato filo dorado": "NO_TEXTURE", "Menú de gala": "NOT_VISUAL"}  # el centro de mesa ya se representa (P-35)
    assert "no tiene foto de textura" in next(w["message"] for w in out["warnings"] if w["code"] == "NO_TEXTURE")
    job = last_render(queue)
    assert job["kind"] == "RENDER_PREVIEW" and job["scope"] == "TENANT"
    p = job["payload"]
    assert [(i["name"], i["candidates"], i["mode"]) for i in p["items"]] == [
        ("Silla Tiffany Dorada", ["silla", "mesa"], "REPLACE"), ("Mantel Velvet Terracota", ["mesa"], "REPLACE"),
        ("Centro de mesa Imperial", ["mesa"], "ADD")]  # P-35: se agrega sobre la mesa
    assert p["photo"]["class_ids"] == {"silla": 3, "mesa": 1}  # "fondo" protegido: nunca es destino
    assert p["upload_url"].startswith("https://pipeline.s3/put/") and isinstance(p["seed"], int)
    assert usage(db, lista["salon"]["tenant"]) == 1


def test_resultado_y_cache_sin_consumir_cuota(client, lista, queue, db):
    r = pedir(client, lista, "mantel", "silla")
    render_id = r.json()["id"]
    callback(client, last_render(queue)["job_id"], status="DONE", provider_used="LOCAL", duration_ms=48000,
             result={"assignments": [{"item_id": lista["silla"], "class": "silla"}], "models_version": "abc123", "warnings": []})
    got = client.get(f"/api/v1/ai/renders/{render_id}", headers=lista["salon"]["sales"]).json()
    assert got["status"] == "DONE" and got["generation_time_ms"] == 48000 and got["provider"] == "LOCAL"
    assert got["image_url"].endswith(f"/renders/{render_id}.jpg") and got["assignments"][0]["class"] == "silla"
    jobs = len([j for j in queue if j["kind"] == "RENDER_PREVIEW"])
    # misma combinación (otro orden): caché, al instante, sin GPU y sin cuota
    again = pedir(client, lista, "silla", "mantel")
    assert again.status_code == 200 and again.json()["cached"] is True and again.json()["id"] == render_id
    assert len([j for j in queue if j["kind"] == "RENDER_PREVIEW"]) == jobs and usage(db, lista["salon"]["tenant"]) == 1
    # otra luz = otra combinación
    assert pedir(client, lista, "silla", "mantel", light="AMBER").json()["id"] != render_id


def test_render_fallido_no_cuenta_y_se_puede_repetir(client, lista, queue, db):
    first = pedir(client, lista, "silla").json()
    callback(client, last_render(queue)["job_id"], status="FAILED", provider_used="LOCAL", error="CUDA out of memory")
    got = client.get(f"/api/v1/ai/renders/{first['id']}", headers=lista["salon"]["sales"]).json()
    assert got["status"] == "FAILED" and "CUDA" not in got["error"]
    assert usage(db, lista["salon"]["tenant"]) == 0
    assert pedir(client, lista, "silla").json()["id"] != first["id"]  # un fallido no se sirve de caché


def test_nada_que_pintar(client, lista):
    r = pedir(client, lista, "plato", "menu")
    assert r.status_code == 422 and r.json()["detail"]["code"] == "NOTHING_TO_RENDER" and len(r.json()["detail"]["warnings"]) == 2


def test_cuota_mensual_y_tope_por_minuto(client, lista, queue, db, monkeypatch):
    r = pedir(client, lista, "silla")
    callback(client, last_render(queue)["job_id"], status="DONE", provider_used="LOCAL", duration_ms=1000, result={})
    t = db.get(Tenant, lista["salon"]["tenant"])
    t.max_renders_month = 1
    db.commit()
    r = pedir(client, lista, "mantel")
    assert r.status_code == 429 and r.json()["detail"]["code"] == "QUOTA_EXCEEDED"
    assert pedir(client, lista, "silla").status_code == 200  # la caché se sirve aunque no quede cuota
    t.max_renders_month = None
    db.commit()
    monkeypatch.setattr(renders, "RENDERS_PER_MINUTE", 1)
    r = pedir(client, lista, "mantel")
    assert r.status_code == 429 and r.json()["detail"]["code"] == "RATE_LIMITED"


def test_validaciones_y_aislamiento(client, lista, make_user, db):
    _, otro = make_user(role=UserRole.ADMIN)
    body = {"location_photo_id": lista["photo"], "selected_decoration_ids": [lista["silla"]], "lighting_preset": "WARM"}
    assert client.post(R, json=body, headers=otro).status_code == 404  # foto de otro salón
    r = client.post(R, json={**body, "selected_decoration_ids": ["no-es-uuid"]}, headers=lista["salon"]["sales"])
    assert r.status_code == 422
    r = client.post(R, json={**body, "selected_decoration_ids": [str(uuid.uuid4())]}, headers=lista["salon"]["sales"])
    assert r.status_code == 404
    render_id = pedir(client, lista, "silla").json()["id"]
    assert client.get(f"/api/v1/ai/renders/{render_id}", headers=otro).status_code == 404
    assert client.post(R, json={**body, "quotation_id": str(uuid.uuid4())}, headers=lista["salon"]["sales"]).status_code == 404


def test_foto_en_proceso(client, salon, queue):  # noqa: F811
    photo = upload(client, salon, photo_bytes()).json()
    body = {"location_photo_id": photo["id"], "selected_decoration_ids": [], "lighting_preset": "WARM"}
    assert client.post(R, json=body, headers=salon["sales"]).status_code == 409


def test_textura_procesada_viaja_como_parche_y_embedding(client, lista, queue, db):
    """P-27: al dar de alta la textura se encola EMBED_ITEM; su resultado se usa en los renders siguientes."""
    embed = next(j for j in queue if j["kind"] == "EMBED_ITEM" and j["payload"]["item_id"] == lista["silla"])
    assert embed["payload"]["texture_url"] == "https://texturas.example/tiffany.jpg"
    assert embed["payload"]["category"] == "SILLERIA_MOBILIARIO"  # el pipeline recorta solo la silla de la foto de muestra
    vec = [0.0] * 767 + [1.0]
    callback(client, embed["job_id"], status="DONE", provider_used="LOCAL", duration_ms=800,
             result={"embedding": vec, "texture_url": "https://texturas.example/tiffany.jpg", "color": "#d4af37"})
    db.expire_all()
    it = db.get(DecorationCatalog, uuid.UUID(lista["silla"]))
    assert it.texture_patch_url.endswith("/patch.jpg") and list(it.embedding)[-1] == 1.0 and it.texture_color == "#d4af37"
    pedir(client, lista, "silla")
    payload_item = last_render(queue)["payload"]["items"][0]
    assert payload_item["patch_url"].startswith("https://pipeline.s3/get/") and payload_item["embedding"][-1] == 1.0
    assert payload_item["color"] == "#d4af37"  # color del material: prompt y verificación en el pipeline
    # si cambia la textura, el parche viejo ya no vale
    client.patch(f"/api/v1/catalog/items/{lista['silla']}", json={"texture_sample_url": "https://texturas.example/nueva.jpg"}, headers=lista["salon"]["admin"])
    pedir(client, lista, "silla", light="AMBER")
    assert last_render(queue)["payload"]["items"][0]["patch_url"] is None


def test_alta_calidad_asincrona_con_avance_y_4k(client, lista, queue, db):
    """Sprint 7 · paso 5: siempre 202, el avance llega en los reportes RUNNING y al final hay versión 2K y 4K."""
    r = pedir(client, lista, "silla", level="HIGH")
    assert r.status_code == 202 and r.json()["level"] == "HIGH"
    job = last_render(queue, "RENDER_HIGH")
    assert job["payload"]["upload_4k_url"].endswith(f"/renders/{r.json()['id']}-4k.jpg")
    url = f"/api/v1/ai/renders/{r.json()['id']}"
    callback(client, job["job_id"], status="RUNNING")
    callback(client, job["job_id"], status="RUNNING", result={"progress": 78})
    got = client.get(url, headers=lista["salon"]["sales"]).json()
    assert (got["status"], got["progress"]) == ("RUNNING", 78)  # A05: "Render en alta calidad · 78%"
    callback(client, job["job_id"], status="DONE", provider_used="LOCAL", duration_ms=420000,
             result={"assignments": [], "color_checks": [{"class": "silla", "ok": True}]})
    got = client.get(url, headers=lista["salon"]["sales"]).json()
    assert got["status"] == "DONE" and got["progress"] == 100 and got["image_4k_url"].endswith("-4k.jpg")
    assert got["color_checks"] == [{"class": "silla", "ok": True}] and usage(db, lista["salon"]["tenant"]) == 1
    # la vista previa de la misma combinación es otra (el nivel entra en la llave de caché)
    assert pedir(client, lista, "silla").json()["id"] != got["id"]


@pytest.fixture
def cotizacion(client, lista):
    h = lista["salon"]["sales"]
    lead = client.post("/api/v1/crm/leads", json={**NEW_LEAD, "guest_count": 100}, headers=h).json()
    q = client.post("/api/v1/quotations", json={"lead_id": lead["id"]}, headers=h)
    assert q.status_code == 201, q.text
    return q.json()


def _listo(client, lista, queue, *keys, light="WARM"):
    r = pedir(client, lista, *keys, light=light).json()
    callback(client, last_render(queue)["job_id"], status="DONE", provider_used="LOCAL", duration_ms=1000, result={})
    return r["id"]


def test_adjuntar_render_a_la_cotizacion(client, lista, queue, cotizacion, make_user):
    """SRS §2.4 paso 4: el render se adjunta a la cotización formal; el mismo render (caché) puede ir en otra."""
    h = lista["salon"]["sales"]
    q = cotizacion["id"]
    pendiente = pedir(client, lista, "mantel").json()["id"]
    assert client.post(f"/api/v1/quotations/{q}/renders/{pendiente}", headers=h).status_code == 409  # todavía no está listo
    render_id = _listo(client, lista, queue, "silla")
    r = client.post(f"/api/v1/quotations/{q}/renders/{render_id}", headers=h)
    assert r.status_code == 200 and r.json()["quotation_id"] == q
    assert client.post(f"/api/v1/quotations/{q}/renders/{render_id}", headers=h).json()["id"] == render_id  # idempotente
    otra = client.post("/api/v1/quotations", json={"lead_id": cotizacion["lead_id"]}, headers=h).json()
    copia = client.post(f"/api/v1/quotations/{otra['id']}/renders/{render_id}", headers=h).json()
    assert copia["id"] != render_id and copia["quotation_id"] == otra["id"] and copia["image_url"].endswith(f"/renders/{render_id}.jpg")
    assert [x["id"] for x in client.get(f"/api/v1/quotations/{q}/renders", headers=h).json()] == [render_id]
    _, otro = make_user()
    assert client.post(f"/api/v1/quotations/{q}/renders/{render_id}", headers=otro).status_code in (403, 404)  # otro salón


def test_adjuntar_solo_en_borrador(client, lista, queue, cotizacion, db):
    from app.models import Quotation, QuotationStatus

    render_id = _listo(client, lista, queue, "silla")
    db.get(Quotation, uuid.UUID(cotizacion["id"])).status = QuotationStatus.SENT
    db.commit()
    assert client.post(f"/api/v1/quotations/{cotizacion['id']}/renders/{render_id}", headers=lista["salon"]["sales"]).status_code == 409


def test_impacto_en_la_cotizacion_con_el_motor_de_la_fase_1(client, lista, cotizacion):
    """SRS §2.4 paso 2: al cambiar insumos en A05 se ve cuánto cambia la cotización (reglas, IVA), sin guardar nada."""
    h = lista["salon"]["sales"]
    q = cotizacion["id"]
    client.post(f"/api/v1/quotations/{q}/items", json={"catalog_item_id": lista["mantel"], "quantity": 10}, headers=h)
    r = client.post(f"/api/v1/quotations/{q}/impact", json={"decoration_ids": [lista["silla"], lista["mantel"]]}, headers=h)
    assert r.status_code == 200, r.text
    out = r.json()
    assert [a["item_name"] for a in out["added"]] == ["Silla Tiffany Dorada"] and float(out["added"][0]["quantity"]) == 100  # P-21
    assert out["already_in_quotation"] == [lista["mantel"]]
    assert float(out["difference"]) >= 100 * 100 and float(out["new_total"]) > float(out["current_total"])  # 100 sillas de $100
    assert float(client.get(f"/api/v1/quotations/{q}", headers=h).json()["total"]) == float(out["current_total"])  # no cambió nada


def test_render_marcado_no_se_adjunta_solo(client, lista, queue, cotizacion):
    """DEC vajilla por instancia: si falla el conteo o la escala de los platos (o el color), el render queda marcado,
    no se adjunta automáticamente aunque se haya pedido con la cotización, y adjuntarlo a mano pide confirmación."""
    h = lista["salon"]["sales"]
    q = cotizacion["id"]
    r = pedir(client, lista, "silla", quotation_id=q).json()
    check = {"plates_before": 7, "plates_after": 2, "count_ok": False, "scale": [], "scale_ok": True, "ok": False}
    callback(client, last_render(queue)["job_id"], status="DONE", provider_used="LOCAL", duration_ms=1000,
             result={"checks_ok": False, "tableware_check": check,
                     "warnings": [{"item_id": None, "code": "TABLEWARE_MISMATCH", "message": "La vajilla del render no coincide"}]})
    got = client.get(f"/api/v1/ai/renders/{r['id']}", headers=h).json()
    assert got["checks_ok"] is False and got["quotation_id"] is None and got["tableware_check"]["plates_after"] == 2
    assert any(w["code"] == "TABLEWARE_MISMATCH" for w in got["warnings"])
    assert client.get(f"/api/v1/quotations/{q}/renders", headers=h).json() == []
    no = client.post(f"/api/v1/quotations/{q}/renders/{r['id']}", headers=h)
    assert no.status_code == 409 and no.json()["detail"]["code"] == "QUALITY_CHECK_FAILED"
    assert client.post(f"/api/v1/quotations/{q}/renders/{r['id']}?confirm=true", headers=h).status_code == 200
