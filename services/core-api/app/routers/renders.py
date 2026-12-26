"""Render de ambientación · SRS §5 `POST /api/v1/ai/render-decoration` · SRS §2.3 pasos 3 a 5 · Plan Fase 2, Sprints 6 y 7.

- Contrato exacto del SRS §5 + campos extra aprobados: `level` (P-25, P-23) y `quotation_id` opcional (P-26).
- Protegido por AMBIENTACION_IA; cuota mensual (P-32) y tope por minuto. **Un acierto de caché responde al instante y
  no consume cuota** (DEC 06/11/2026).
- Respuesta (P-25): `200` con la imagen si sale de la caché o termina en ~6 s; si no, `202` con el id para consultar
  `GET /api/v1/ai/renders/{id}`.
- Nivel HIGH (Sprint 7): SDXL completo + Upscaling 2K/4K (paso 5), asíncrono con avance (`progress`, 0-100).
- P-35 (Sprint 7): los arreglos florales y centros de mesa se AGREGAN en la franja central de la mesa (modo "agregar").
- Adjuntar un render a la cotización (SRS §2.4 paso 4): `POST /api/v1/quotations/{id}/renders/{render_id}`.
- Si un insumo no se puede representar (sin foto de textura, no es decoración visible, no hay dónde ponerlo en esta
  foto) la respuesta lo dice con un aviso por insumo; nunca se inventa una textura.
"""
import hashlib
import json
import os
import time
import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app import ai, clock, storage
from app.activity import SystemActor, log
from app.db import get_db
from app.models import (
    AiJob, AiJobKind, AiJobStatus, AIRenderCache, CatalogCategory, DecorationCatalog, Lead, LocationPhoto, Module, PhotoStatus,
    Quotation, QuotationStatus, RenderLevel, Tenant, UsageEvent, UsageKind, User,
)
from app.modules import check_quota, effective, lock_tenant, record_usage, require_module
from app.routers.ai_admin import RESULT_HANDLERS
from app.schemas import RenderDecorationIn
from app.security import crm_user

router = APIRouter(prefix="/api/v1/ai", tags=["Ambientación IA"], dependencies=[Depends(require_module(Module.AMBIENTACION_IA))])

# Versión del pipeline de render que entra en la llave de caché: súbela al cambiar modelos o parámetros del render
# (ai-pipeline devuelve su `models_version` en cada resultado y queda guardado con el render).
AI_RENDER_VERSION = os.environ.get("AI_RENDER_VERSION", "2")  # 2: revisión de calidad del Sprint 6 y Sprint 7
RENDERS_PER_MINUTE = int(os.environ.get("RENDERS_PER_MINUTE", "6"))  # P-32: tope por minuto (costo de la GPU)
WAIT_SECONDS = float(os.environ.get("RENDER_WAIT_SECONDS", "6"))  # P-25: espera antes de responder 202

# Qué clase de la foto puede reemplazar cada categoría del catálogo, en orden de preferencia. En MATCH_CATEGORIES el
# Embedding Match elige entre las que haya en la foto (mobiliario: silla o mesa); en las demás va la primera que exista
# (un mantel va sobre la cubierta; solo si no hay cubierta, sobre la mesa).
MATCH_CATEGORIES = {CatalogCategory.SILLERIA_MOBILIARIO}
TARGETS = {
    CatalogCategory.MANTELERIA_TEXTILES: ["mantel", "mesa"],
    CatalogCategory.SILLERIA_MOBILIARIO: ["silla", "mesa"],
    CatalogCategory.VAJILLA_CRISTALERIA: ["vajilla"],
    CatalogCategory.PISTA_ESCENARIO: ["pista", "escenario"],
    CatalogCategory.ENTRADA_RECEPCION: ["arco", "entrada"],
    CatalogCategory.EXTERIORES: ["carpa"],
    CatalogCategory.DISENO_FLORAL: ["mantel", "mesa"],  # P-35: se agrega sobre la cubierta, no reemplaza nada
}
ADD_CATEGORIES = {CatalogCategory.DISENO_FLORAL}
NOT_IN_PREVIEW = {CatalogCategory.ILUMINACION: "la iluminación (usa lighting_preset)"}


class RenderOut(BaseModel):
    id: uuid.UUID
    status: AiJobStatus
    cached: bool = False
    level: RenderLevel
    lighting_preset: str
    location_photo_id: uuid.UUID | None
    quotation_id: uuid.UUID | None
    selected_decoration_ids: list[str]
    image_url: str | None  # URL firmada de 15 min (en HIGH, la versión 2K)
    image_4k_url: str | None = None  # solo HIGH (paso 5)
    progress: int | None = None  # 0-100 mientras corre (barra de A05)
    generation_time_ms: int | None
    provider: str | None
    warnings: list[dict]
    assignments: list[dict]
    color_checks: list[dict] = []
    tableware_check: dict | None = None  # conteo (±1) y escala (±25 %) de los platos (DEC vajilla por instancia)
    checks_ok: bool = True  # False: el render quedó marcado; no se adjunta solo a la cotización
    error: str | None


def _out(r: AIRenderCache, cached: bool = False, extra_warnings: list[dict] | None = None, progress: int | None = None) -> RenderOut:
    data = r.selected_items_json or {}
    done = r.status == AiJobStatus.DONE and r.rendered_image_url
    return RenderOut(
        id=r.id, status=r.status, cached=cached, level=r.level, lighting_preset=r.lighting_preset.value,
        location_photo_id=r.location_photo_id, quotation_id=r.quotation_id, selected_decoration_ids=data.get("decoration_ids", []),
        image_url=storage.presign(storage.key_of(r.rendered_image_url)) if done else None,
        # de la URL guardada (no del id): una copia adjunta a otra cotización apunta a los mismos archivos
        image_4k_url=storage.presign(storage.key_of(r.rendered_image_url).removesuffix(".jpg") + "-4k.jpg") if done and r.level == RenderLevel.HIGH else None,
        progress=100 if r.status == AiJobStatus.DONE else progress, color_checks=data.get("color_checks", []),
        tableware_check=data.get("tableware_check"), checks_ok=data.get("checks_ok", True),
        generation_time_ms=r.generation_time_ms, provider=r.provider.value if r.provider else None,
        warnings=extra_warnings if extra_warnings is not None else (r.warnings or []), assignments=data.get("assignments", []),
        error="No se pudo generar el render. Inténtalo de nuevo." if r.status == AiJobStatus.FAILED else None,
    )


def _warn(item: DecorationCatalog, code: str, message: str) -> dict:
    return {"item_id": str(item.id), "item_name": item.item_name, "code": code, "message": message}


def _photo_classes(db: Session, photo: LocationPhoto) -> dict[str, int]:
    """Clases que hay en la foto (del último pre-proceso), sin las protegidas: "fondo" nunca se reemplaza."""
    job = db.scalar(select(AiJob).where(AiJob.ref_id == photo.id, AiJob.kind == AiJobKind.PREPROCESS, AiJob.status == AiJobStatus.DONE)
                    .order_by(AiJob.created_at.desc()).limit(1))
    classes = ((job.result or {}).get("classes") or {}) if job else {}
    return {n: c["id"] for n, c in classes.items() if isinstance(c, dict) and not c.get("protected")}


def cache_key(photo: LocationPhoto, items: list[DecorationCatalog], lighting: str, level: str) -> str:
    """DEC 06/11/2026: foto + versión de sus máscaras + insumos en orden canónico (con su textura) + luz + nivel + modelos."""
    raw = json.dumps({"photo": str(photo.id), "masks": photo.masks_version, "items": sorted([str(i.id), i.texture_sample_url or ""] for i in items),
                      "light": lighting, "level": level, "models": AI_RENDER_VERSION}, sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()


def _fresh(item: DecorationCatalog) -> bool:
    """Parche, color y embedding de la textura vigente (si no, el pipeline la procesa en el render y se encola EMBED_ITEM)."""
    return bool(item.texture_patch_url and item.texture_color and item.texture_source_url == item.texture_sample_url)


def _item_payload(item: DecorationCatalog, candidates: list[str]) -> dict:
    fresh = _fresh(item)
    return {"id": str(item.id), "name": item.item_name, "category": item.category.value, "candidates": candidates,
            "mode": "ADD" if item.category in ADD_CATEGORIES else "REPLACE", "color": item.texture_color if fresh else None,
            "texture_url": item.texture_sample_url,
            "patch_url": storage.presign(storage.key_of(item.texture_patch_url), "pipeline", "get", storage.URL_TTL_SECONDS) if fresh else None,
            "embedding": [float(v) for v in item.embedding] if fresh and item.embedding is not None else None}


@router.post("/render-decoration", response_model=RenderOut,
             summary="Genera render fotorrealista de ambientación combinando foto del salón e insumos decorativos",
             responses={202: {"description": "En proceso: consultar GET /api/v1/ai/renders/{id} (P-25)"},
                        422: {"description": "Ningún insumo se puede representar (avisos por insumo)"},
                        429: {"description": "Límite mensual de renders del plan o tope por minuto (P-32)"}})
def render_decoration(body: RenderDecorationIn, response: Response, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    photo = db.scalar(select(LocationPhoto).where(LocationPhoto.id == body.location_photo_id, LocationPhoto.tenant_id == user.tenant_id,
                                                  LocationPhoto.archived_at.is_(None)))
    if photo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Foto no encontrada")
    if photo.status != PhotoStatus.READY:
        raise HTTPException(status.HTTP_409_CONFLICT, "La foto todavía no está lista (profundidad y máscaras)")
    quotation = _quotation(db, user, body.quotation_id) if body.quotation_id else None
    if quotation is not None and quotation.status != QuotationStatus.DRAFT:
        raise HTTPException(status.HTTP_409_CONFLICT, "Solo se adjuntan renders a una cotización en borrador")
    try:
        ids = list(dict.fromkeys(uuid.UUID(i) for i in body.selected_decoration_ids))
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "selected_decoration_ids debe traer ids de insumos del catálogo")
    if not ids:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Elige al menos un insumo del catálogo")
    items = db.scalars(select(DecorationCatalog).where(DecorationCatalog.id.in_(ids), DecorationCatalog.tenant_id == user.tenant_id,
                                                       DecorationCatalog.archived_at.is_(None))).all()
    if len(items) != len(ids):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Algún insumo no existe en tu catálogo o está archivado")
    items = sorted(items, key=lambda i: ids.index(i.id))

    present = _photo_classes(db, photo)
    warnings, renderable = [], []
    for item in items:
        targets = TARGETS.get(item.category)
        if item.category in NOT_IN_PREVIEW:
            warnings.append(_warn(item, "NOT_IN_PREVIEW", f"«{item.item_name}»: {NOT_IN_PREVIEW[item.category]} no se representa en la vista previa."))
        elif targets is None:
            warnings.append(_warn(item, "NOT_VISUAL", f"«{item.item_name}» no es decoración visible; no aparece en el render."))
        elif not item.texture_sample_url:
            warnings.append(_warn(item, "NO_TEXTURE", f"«{item.item_name}» no tiene foto de textura en el catálogo: no se puede representar. Agrégala en el Catálogo."))
        elif not any(t in present for t in targets):
            warnings.append(_warn(item, "NO_TARGET", f"En esta foto no hay dónde poner «{item.item_name}» ({' o '.join(targets)})."))
        else:
            found = [t for t in targets if t in present]
            renderable.append((item, found if item.category in MATCH_CATEGORIES else found[:1]))
    if not renderable:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, {
            "code": "NOTHING_TO_RENDER", "message": "Ninguno de los insumos elegidos se puede representar en esta foto.", "warnings": warnings})

    key = cache_key(photo, [i for i, _ in renderable], body.lighting_preset.value, body.level.value)
    _expire_dead(db, user.tenant_id)  # antes de la caché y de la cuota: un render muerto no se reparte ni retiene cupo
    cached = (select(AIRenderCache).where(AIRenderCache.tenant_id == user.tenant_id, AIRenderCache.cache_key == key,
                                          AIRenderCache.status != AiJobStatus.FAILED).order_by(AIRenderCache.created_at.desc()).limit(1))
    hit = db.scalar(cached)
    if hit is None:  # la misma combinación pedida dos veces a la vez: la segunda espera aquí y recibe el render de la primera
        lock_tenant(db, user.tenant_id)
        hit = db.scalar(cached)
        if hit is not None:
            db.commit()  # suelta a la empresa: abajo se bloquea la cotización
    if hit is not None:  # caché: la misma combinación no vuelve a la GPU ni consume cuota
        if hit.status != AiJobStatus.DONE:
            response.status_code = status.HTTP_202_ACCEPTED
        if hit.status == AiJobStatus.DONE and quotation is not None and (hit.selected_items_json or {}).get("checks_ok", True):
            quotation = _quotation(db, user, quotation.id, lock=True)
            if quotation.status != QuotationStatus.DRAFT:
                raise HTTPException(status.HTTP_409_CONFLICT, "Solo se adjuntan renders a una cotización en borrador")
            hit = _attach(db, user, quotation, hit)
            db.commit()
        out = _out(hit, cached=hit.status == AiJobStatus.DONE, extra_warnings=warnings + [w for w in hit.warnings or [] if w not in warnings])
        out.selected_decoration_ids = [str(i) for i in ids]
        return out

    check_quota(db, user.tenant_id, UsageKind.RENDER)
    recent = db.scalar(select(func.count()).select_from(AIRenderCache).where(
        AIRenderCache.tenant_id == user.tenant_id, AIRenderCache.created_at >= clock.now_utc() - timedelta(minutes=1)))
    if recent >= RENDERS_PER_MINUTE:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, {
            "code": "RATE_LIMITED", "message": f"Pediste {recent} renders en el último minuto; espera unos segundos e inténtalo de nuevo."})
    render = AIRenderCache(
        id=uuid.uuid4(), tenant_id=user.tenant_id, location_photo_id=photo.id, quotation_id=body.quotation_id, cache_key=key,
        level=body.level, lighting_preset=body.lighting_preset, status=AiJobStatus.QUEUED, warnings=warnings,
        selected_items_json={"location_photo_id": str(photo.id), "decoration_ids": [str(i) for i in ids], "cache_key": key,
                             "masks_version": photo.masks_version, "lighting_preset": body.lighting_preset.value, "level": body.level.value})
    db.add(render)
    db.flush()
    record_usage(db, user.tenant_id, UsageKind.RENDER, ref_id=render.id)
    ttl = storage.URL_TTL_SECONDS
    photo_key = storage.key_of(photo.raw_photo_url).rsplit("/", 1)[0]
    high = body.level == RenderLevel.HIGH
    job = ai.submit(db, AiJobKind.RENDER_HIGH if high else AiJobKind.RENDER_PREVIEW, {
        "render_id": str(render.id), "level": body.level.value, "lighting_preset": body.lighting_preset.value, "seed": int(key[:8], 16),
        "photo": {"source_url": storage.presign(f"{photo_key}/raw.jpg", "pipeline", "get", ttl),
                  "segmentation_url": storage.presign(f"{photo_key}/segmentation.png", "pipeline", "get", ttl),
                  "depth_url": storage.presign(f"{photo_key}/depth_preview.png", "pipeline", "get", ttl), "class_ids": present},
        "items": [_item_payload(i, c) for i, c in renderable],
        "upload_url": storage.presign(_render_key(render), "pipeline", "put", ttl),
        **({"upload_4k_url": storage.presign(_render_key(render, "4k"), "pipeline", "put", ttl)} if high else {}),
    }, tenant_id=user.tenant_id, ref_id=render.id)
    if job.status == AiJobStatus.FAILED:  # la cola no respondió
        _fail(db, render, job.error)
    for item, _ in renderable:  # P-27: las texturas sin parche/embedding se procesan para la próxima vez
        if not _fresh(item):
            submit_embedding(db, item)
    db.commit()

    deadline = time.monotonic() + (0 if high else WAIT_SECONDS)  # la alta calidad siempre es asíncrona
    while render.status in (AiJobStatus.QUEUED, AiJobStatus.RUNNING) and time.monotonic() < deadline:
        time.sleep(0.5)
        db.expire_all()
        render = db.get(AIRenderCache, render.id)
    if render.status in (AiJobStatus.QUEUED, AiJobStatus.RUNNING):
        response.status_code = status.HTTP_202_ACCEPTED
    return _out(render)


@router.get("/renders/{render_id}", response_model=RenderOut, summary="Estado de un render: en cola, listo (con su imagen) o fallido (P-25)")
def get_render(render_id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    render = db.scalar(select(AIRenderCache).where(AIRenderCache.id == render_id, AIRenderCache.tenant_id == user.tenant_id))
    if render is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Render no encontrado")
    if render.status in (AiJobStatus.QUEUED, AiJobStatus.RUNNING):
        _expire_dead(db, user.tenant_id)
        db.refresh(render)
    progress = None
    if render.status in (AiJobStatus.QUEUED, AiJobStatus.RUNNING):
        job = db.scalar(select(AiJob).where(AiJob.ref_id == render.id, AiJob.kind.in_([AiJobKind.RENDER_PREVIEW, AiJobKind.RENDER_HIGH]))
                        .order_by(AiJob.created_at.desc()).limit(1))
        if job is not None and job.status == AiJobStatus.RUNNING:
            progress = int((job.result or {}).get("progress", 0))
            out = _out(render, progress=progress)
            out.status = AiJobStatus.RUNNING
            return out
    return _out(render)


def _render_key(render: AIRenderCache, variant: str = "") -> str:
    """En HIGH, `{id}.jpg` es la versión 2K y `{id}-4k.jpg` la 4K (misma ruta: sin columna nueva)."""
    suffix = f"-{variant}" if variant else ""
    return f"tenants/{render.tenant_id}/renders/{render.id}{suffix}.jpg"


def _fail(db: Session, render: AIRenderCache, error: str | None) -> None:
    """Un render fallido no cuenta en la cuota del mes."""
    render.status, render.error, render.finished_at = AiJobStatus.FAILED, error, clock.now_utc()
    db.execute(delete(UsageEvent).where(UsageEvent.ref_id == render.id, UsageEvent.kind == UsageKind.RENDER))


def _expire_dead(db: Session, tenant_id: uuid.UUID) -> None:
    """Da por fallidos los renders del salón que pasaron su vigencia sin resultado. Si otra petición ya está venciendo uno,
    `ai.expire` espera a que confirme: lo que se consulte después lo ve fallido."""
    overdue = select(AIRenderCache).where(
        AIRenderCache.tenant_id == tenant_id, AIRenderCache.status.in_([AiJobStatus.QUEUED, AiJobStatus.RUNNING]),
        AIRenderCache.created_at < clock.now_utc() - timedelta(seconds=ai.JOB_TTL_SECONDS)).order_by(AIRenderCache.id)
    for render in db.scalars(overdue).all():
        if lost := ai.expire(db, render.id, AiJobKind.RENDER_PREVIEW, AiJobKind.RENDER_HIGH):
            _fail(db, render, lost.error)
    db.commit()


def submit_embedding(db: Session, item: DecorationCatalog) -> None:
    """P-27: parche + embedding de la textura de un insumo (solo si el salón tiene el módulo de IA)."""
    tenant = db.get(Tenant, item.tenant_id)
    if not item.texture_sample_url or Module.AMBIENTACION_IA.value not in effective(tenant):
        return
    ai.submit(db, AiJobKind.EMBED_ITEM, {
        "item_id": str(item.id), "texture_url": item.texture_sample_url, "category": item.category.value,
        "patch_upload_url": storage.presign(f"tenants/{item.tenant_id}/catalog/{item.id}/patch.jpg", "pipeline", "put", storage.URL_TTL_SECONDS),
    }, tenant_id=item.tenant_id, ref_id=item.id)


def _apply_render(db: Session, job: AiJob) -> None:
    render = db.get(AIRenderCache, job.ref_id)
    if render is None or render.tenant_id != job.tenant_id:
        return
    if job.status != AiJobStatus.DONE:
        _fail(db, render, job.error)
        return
    result = job.result or {}
    render.status, render.finished_at = AiJobStatus.DONE, clock.now_utc()
    render.rendered_image_url = storage.uri(_render_key(render))
    render.generation_time_ms = job.duration_ms  # SRS §4: tiempo real en el proveedor que lo hizo
    render.provider = job.provider_used or job.provider
    render.warnings = (render.warnings or []) + [w for w in result.get("warnings", []) if w not in (render.warnings or [])]
    render.selected_items_json = {**(render.selected_items_json or {}), "assignments": result.get("assignments", []),
                                  "models_version": result.get("models_version"), "repainted_pct": result.get("repainted_pct"),
                                  "color_checks": result.get("color_checks", []), "tableware_check": result.get("tableware_check"),
                                  "checks_ok": result.get("checks_ok", True)}
    q = db.get(Quotation, render.quotation_id, with_for_update=True) if render.quotation_id else None
    if q is not None and (not result.get("checks_ok", True) or q.status != QuotationStatus.DRAFT):  # marcado o ya enviada: no se adjunta solo; el ejecutivo decide
        render.selected_items_json = {**render.selected_items_json, "requested_quotation_id": str(render.quotation_id)}
        render.quotation_id = None
    elif q is not None:
        lead = db.get(Lead, q.lead_id)
        if lead is not None:
            log(db, lead, SystemActor(render.tenant_id, "Ambientación IA"), "QUOTATION", f"Adjuntó un render de ambientación a la cotización {q.quote_number}")


def _apply_embedding(db: Session, job: AiJob) -> None:
    item = db.get(DecorationCatalog, job.ref_id)
    result = job.result or {}
    if item is None or item.tenant_id != job.tenant_id or job.status != AiJobStatus.DONE:
        return
    if result.get("texture_url") != item.texture_sample_url:
        return  # la textura cambió mientras se procesaba: vale el trabajo nuevo
    item.embedding, item.texture_color = result["embedding"], result.get("color")
    item.texture_patch_url = storage.uri(f"tenants/{item.tenant_id}/catalog/{item.id}/patch.jpg")
    item.texture_source_url = item.texture_sample_url


RESULT_HANDLERS[AiJobKind.RENDER_PREVIEW] = _apply_render
RESULT_HANDLERS[AiJobKind.RENDER_HIGH] = _apply_render
RESULT_HANDLERS[AiJobKind.EMBED_ITEM] = _apply_embedding


# ---------- Sprint 7 · adjuntar a la cotización (SRS §2.4 paso 4: "adjuntarla a la cotización formal en PDF") ----------
quotation_router = APIRouter(prefix="/api/v1/quotations", tags=["Ambientación IA"], dependencies=[Depends(require_module(Module.AMBIENTACION_IA))])


def _quotation(db: Session, user: User, quotation_id: uuid.UUID, lock: bool = False) -> Quotation:
    query = select(Quotation).where(Quotation.id == quotation_id, Quotation.tenant_id == user.tenant_id)
    q = db.scalar(query.with_for_update().execution_options(populate_existing=True) if lock else query)
    if q is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cotización no encontrada")
    return q


def _attach(db: Session, user: User, q: Quotation, r: AIRenderCache) -> AIRenderCache:
    if r.quotation_id not in (None, q.id):  # el mismo render (caché) ya está en otra cotización: cada una tiene su fila
        r = AIRenderCache(id=uuid.uuid4(), tenant_id=r.tenant_id, location_photo_id=r.location_photo_id, cache_key=r.cache_key, level=r.level,
                          lighting_preset=r.lighting_preset, status=r.status, provider=r.provider, warnings=r.warnings,
                          selected_items_json=r.selected_items_json, rendered_image_url=r.rendered_image_url,
                          generation_time_ms=r.generation_time_ms, finished_at=r.finished_at)
        db.add(r)
    if r.quotation_id != q.id:
        r.quotation_id = q.id
        lead = db.get(Lead, q.lead_id)
        if lead is not None:
            log(db, lead, user, "QUOTATION", f"Adjuntó un render de ambientación a la cotización {q.quote_number}")
    return r


@quotation_router.post("/{quotation_id}/renders/{render_id}", response_model=RenderOut, summary="Adjunta un render a la cotización (SRS §2.4 paso 4)")
def attach_render(quotation_id: uuid.UUID, render_id: uuid.UUID, confirm: bool = False, user: User = Depends(crm_user),
                  db: Session = Depends(get_db)):
    q = _quotation(db, user, quotation_id, lock=True)
    if q.status != QuotationStatus.DRAFT:
        raise HTTPException(status.HTTP_409_CONFLICT, "Solo se adjuntan renders a una cotización en borrador")
    r = db.scalar(select(AIRenderCache).where(AIRenderCache.id == render_id, AIRenderCache.tenant_id == user.tenant_id))
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Render no encontrado")
    if r.status != AiJobStatus.DONE:
        raise HTTPException(status.HTTP_409_CONFLICT, "El render todavía no está listo")
    if not (r.selected_items_json or {}).get("checks_ok", True) and not confirm:  # DEC: un render marcado se adjunta solo a propósito
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "QUALITY_CHECK_FAILED",
            "message": "Este render no pasó las verificaciones (vajilla o color). Revísalo; si aun así quieres adjuntarlo, confírmalo."})
    r = _attach(db, user, q, r)
    db.commit()
    return _out(r)


@quotation_router.get("/{quotation_id}/renders", response_model=list[RenderOut], summary="Renders adjuntos a la cotización")
def quotation_renders(quotation_id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    q = _quotation(db, user, quotation_id)
    return [_out(r) for r in db.scalars(select(AIRenderCache).where(AIRenderCache.quotation_id == q.id, AIRenderCache.status == AiJobStatus.DONE)
                                        .order_by(AIRenderCache.created_at))]
