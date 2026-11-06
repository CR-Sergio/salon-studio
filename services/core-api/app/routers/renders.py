"""Render de ambientación · SRS §5 `POST /api/v1/ai/render-decoration` · SRS §2.3 pasos 3 y 4 · Plan Fase 2, Sprint 6.

- Contrato exacto del SRS §5 + campos extra aprobados: `level` (P-25, P-23) y `quotation_id` opcional (P-26).
- Protegido por AMBIENTACION_IA; cuota mensual (P-32) y tope por minuto. **Un acierto de caché responde al instante y
  no consume cuota** (DEC 06/11/2026).
- Respuesta (P-25): `200` con la imagen si sale de la caché o termina en ~6 s; si no, `202` con el id para consultar
  `GET /api/v1/ai/renders/{id}`.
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
from app.db import get_db
from app.models import (
    AiJob, AiJobKind, AiJobStatus, AIRenderCache, CatalogCategory, DecorationCatalog, LocationPhoto, Module, PhotoStatus,
    Quotation, RenderLevel, Tenant, UsageEvent, UsageKind, User,
)
from app.modules import check_quota, effective, record_usage, require_module
from app.routers.ai_admin import RESULT_HANDLERS
from app.schemas import RenderDecorationIn
from app.security import crm_user

router = APIRouter(prefix="/api/v1/ai", tags=["Ambientación IA"], dependencies=[Depends(require_module(Module.AMBIENTACION_IA))])

# Versión del pipeline de render que entra en la llave de caché: súbela al cambiar modelos o parámetros del render
# (ai-pipeline devuelve su `models_version` en cada resultado y queda guardado con el render).
AI_RENDER_VERSION = os.environ.get("AI_RENDER_VERSION", "1")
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
}
NOT_IN_PREVIEW = {CatalogCategory.DISENO_FLORAL: "los arreglos florales", CatalogCategory.ILUMINACION: "la iluminación (usa lighting_preset)"}


class RenderOut(BaseModel):
    id: uuid.UUID
    status: AiJobStatus
    cached: bool = False
    level: RenderLevel
    lighting_preset: str
    location_photo_id: uuid.UUID | None
    quotation_id: uuid.UUID | None
    selected_decoration_ids: list[str]
    image_url: str | None  # URL firmada de 15 min
    generation_time_ms: int | None
    provider: str | None
    warnings: list[dict]
    assignments: list[dict]
    error: str | None


def _out(r: AIRenderCache, cached: bool = False, extra_warnings: list[dict] | None = None) -> RenderOut:
    data = r.selected_items_json or {}
    return RenderOut(
        id=r.id, status=r.status, cached=cached, level=r.level, lighting_preset=r.lighting_preset.value,
        location_photo_id=r.location_photo_id, quotation_id=r.quotation_id, selected_decoration_ids=data.get("decoration_ids", []),
        image_url=storage.presign(storage.key_of(r.rendered_image_url)) if r.status == AiJobStatus.DONE and r.rendered_image_url else None,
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


def _item_payload(item: DecorationCatalog, candidates: list[str]) -> dict:
    fresh = item.texture_patch_url and item.texture_source_url == item.texture_sample_url  # parche de la textura vigente
    return {"id": str(item.id), "name": item.item_name, "category": item.category.value, "candidates": candidates,
            "texture_url": item.texture_sample_url,
            "patch_url": storage.presign(storage.key_of(item.texture_patch_url), "pipeline", "get", storage.URL_TTL_SECONDS) if fresh else None,
            "embedding": [float(v) for v in item.embedding] if fresh and item.embedding is not None else None}


@router.post("/render-decoration", response_model=RenderOut,
             summary="Genera render fotorrealista de ambientación combinando foto del salón e insumos decorativos",
             responses={202: {"description": "En proceso: consultar GET /api/v1/ai/renders/{id} (P-25)"},
                        422: {"description": "Ningún insumo se puede representar (avisos por insumo)"},
                        429: {"description": "Límite mensual de renders del plan o tope por minuto (P-32)"},
                        501: {"description": "Nivel HIGH: Sprint 7"}})
def render_decoration(body: RenderDecorationIn, response: Response, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    if body.level == RenderLevel.HIGH:
        raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "La alta calidad (paso 5, upscaling) llega en la Fase 2 · Sprint 7")
    photo = db.scalar(select(LocationPhoto).where(LocationPhoto.id == body.location_photo_id, LocationPhoto.tenant_id == user.tenant_id,
                                                  LocationPhoto.archived_at.is_(None)))
    if photo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Foto no encontrada")
    if photo.status != PhotoStatus.READY:
        raise HTTPException(status.HTTP_409_CONFLICT, "La foto todavía no está lista (profundidad y máscaras)")
    if body.quotation_id and db.scalar(select(Quotation.id).where(Quotation.id == body.quotation_id, Quotation.tenant_id == user.tenant_id)) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cotización no encontrada")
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
    hit = db.scalar(select(AIRenderCache).where(AIRenderCache.tenant_id == user.tenant_id, AIRenderCache.cache_key == key,
                                                AIRenderCache.status != AiJobStatus.FAILED).order_by(AIRenderCache.created_at.desc()).limit(1))
    if hit is not None:  # caché: la misma combinación no vuelve a la GPU ni consume cuota
        if hit.status != AiJobStatus.DONE:
            response.status_code = status.HTTP_202_ACCEPTED
        return _out(hit, cached=hit.status == AiJobStatus.DONE, extra_warnings=warnings + [w for w in hit.warnings or [] if w not in warnings])

    check_quota(db, user.tenant_id, UsageKind.RENDER)  # también bloquea al tenant: los conteos van en fila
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
    job = ai.submit(db, AiJobKind.RENDER_PREVIEW, {
        "render_id": str(render.id), "level": body.level.value, "lighting_preset": body.lighting_preset.value, "seed": int(key[:8], 16),
        "photo": {"source_url": storage.presign(f"{photo_key}/raw.jpg", "pipeline", "get", ttl),
                  "segmentation_url": storage.presign(f"{photo_key}/segmentation.png", "pipeline", "get", ttl),
                  "depth_url": storage.presign(f"{photo_key}/depth_preview.png", "pipeline", "get", ttl), "class_ids": present},
        "items": [_item_payload(i, c) for i, c in renderable],
        "upload_url": storage.presign(_render_key(render), "pipeline", "put", ttl),
    }, tenant_id=user.tenant_id, ref_id=render.id)
    if job.status == AiJobStatus.FAILED:  # la cola no respondió
        _fail(db, render, job.error)
    for item, _ in renderable:  # P-27: las texturas sin parche/embedding se procesan para la próxima vez
        if item.texture_source_url != item.texture_sample_url:
            submit_embedding(db, item)
    db.commit()

    deadline = time.monotonic() + WAIT_SECONDS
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
    return _out(render)


def _render_key(render: AIRenderCache) -> str:
    return f"tenants/{render.tenant_id}/renders/{render.id}.jpg"


def _fail(db: Session, render: AIRenderCache, error: str | None) -> None:
    """Un render fallido no cuenta en la cuota del mes."""
    render.status, render.error, render.finished_at = AiJobStatus.FAILED, error, clock.now_utc()
    db.execute(delete(UsageEvent).where(UsageEvent.ref_id == render.id, UsageEvent.kind == UsageKind.RENDER))


def submit_embedding(db: Session, item: DecorationCatalog) -> None:
    """P-27: parche + embedding de la textura de un insumo (solo si el salón tiene el módulo de IA)."""
    tenant = db.get(Tenant, item.tenant_id)
    if not item.texture_sample_url or Module.AMBIENTACION_IA.value not in effective(tenant):
        return
    ai.submit(db, AiJobKind.EMBED_ITEM, {
        "item_id": str(item.id), "texture_url": item.texture_sample_url,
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
                                  "models_version": result.get("models_version"), "repainted_pct": result.get("repainted_pct")}


def _apply_embedding(db: Session, job: AiJob) -> None:
    item = db.get(DecorationCatalog, job.ref_id)
    result = job.result or {}
    if item is None or item.tenant_id != job.tenant_id or job.status != AiJobStatus.DONE:
        return
    if result.get("texture_url") != item.texture_sample_url:
        return  # la textura cambió mientras se procesaba: vale el trabajo nuevo
    item.embedding = result["embedding"]
    item.texture_patch_url = storage.uri(f"tenants/{item.tenant_id}/catalog/{item.id}/patch.jpg")
    item.texture_source_url = item.texture_sample_url


RESULT_HANDLERS[AiJobKind.RENDER_PREVIEW] = _apply_render
RESULT_HANDLERS[AiJobKind.EMBED_ITEM] = _apply_embedding
