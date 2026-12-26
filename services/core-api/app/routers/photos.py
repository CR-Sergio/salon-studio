"""Fotos base de cada recinto por zona · SRS §5 `POST /api/v1/locations/{id}/photos` · SRS §2.3 pasos 1 y 2 · Plan Fase 2, Sprint 5.

Protegido por el módulo AMBIENTACION_IA (DEC 06/11/2026). Suben ADMIN y SALES (P-29); archiva/borra el ADMIN.
La foto se guarda normalizada (images.normalize), queda en PROCESSING y se encola el pre-proceso en el proveedor
activo (ai.submit); ai-pipeline reporta y RESULT_HANDLERS[PREPROCESS] la deja READY o FAILED.
DEC 06/11/2026: el pipeline busca solo el vocabulario de la zona; el ADMIN puede apagar una clase mal detectada y
volver a procesar la foto. Cada proceso terminado sube `masks_version` (entra en la llave de caché del Sprint 6).
"""
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import ai, clock, images, storage
from app.db import get_db
from app.models import AiJob, AiJobKind, AiJobStatus, AIRenderCache, AreaType, LocationPhoto, Module, PhotoStatus, User
from app.modules import require_module
from app.routers.ai_admin import RESULT_HANDLERS
from app.routers.locations import _get as get_location
from app.schemas import PlainText
from app.security import admin_user, crm_user

router = APIRouter(prefix="/api/v1/locations", tags=["Ambientación IA"], dependencies=[Depends(require_module(Module.AMBIENTACION_IA))])
OUTPUTS = {"depth": "depth.png", "depth_preview": "depth_preview.png", "segmentation": "segmentation.png", "overlay": "overlay.jpg"}


class PhotoOut(BaseModel):
    id: uuid.UUID
    location_id: uuid.UUID
    area_type: AreaType
    label: str | None
    status: PhotoStatus
    created_at: datetime
    photo_url: str  # URLs firmadas de 15 min para el navegador
    depth_preview_url: str | None
    overlay_url: str | None
    detections: list[dict] = []  # cada una con su confianza (score)
    classes: dict[str, dict] = {}  # por clase: color, conteo, confianza máxima, % del área, protegida
    searched: list[str] = []  # vocabulario de la zona que se buscó
    disabled_classes: list[str] = []
    protected: list[str] = []  # "fondo": el render nunca lo toca
    segmentation_url: str | None = None  # mapa de etiquetas (PNG de 8 bits con el id de cada clase)
    masks_version: int = 0
    set_table: bool = False  # DEC 06/11/2026: mesa montada (vajilla detectada); se recomienda la foto de la mesa VACÍA
    error: str | None = None


# DEC 07/11/2026: piezas que delatan una mesa ya montada (foto para el modo Reestilizar, no para Vestir)
SET_TABLE = {"vajilla", "copa", "cubierteria", "servilleta", "centro"}
SET_TABLE_SCORE = 0.45  # con detecciones débiles (0.27-0.32) la mesa vacía de salon-base-01 salía "montada"; la montada da 0.53-0.65


def _key(photo: LocationPhoto, name: str) -> str:
    return f"tenants/{photo.tenant_id}/locations/{photo.location_id}/photos/{photo.id}/{name}"


def _out(photo: LocationPhoto, job: AiJob | None) -> PhotoOut:
    ready = photo.status == PhotoStatus.READY
    return PhotoOut(
        id=photo.id, location_id=photo.location_id, area_type=photo.area_type, label=photo.label, status=photo.status,
        created_at=photo.created_at, photo_url=storage.presign(storage.key_of(photo.raw_photo_url)),
        depth_preview_url=storage.presign(_key(photo, OUTPUTS["depth_preview"])) if ready else None,
        overlay_url=storage.presign(_key(photo, OUTPUTS["overlay"])) if ready else None,
        detections=((job.result or {}).get("detections") or []) if job and ready else [],
        # las fotos procesadas antes del 06/11/2026 traen "classes" como {nombre: id}: no hay resumen que mostrar
        classes={k: v for k, v in ((job.result or {}).get("classes") or {}).items() if isinstance(v, dict)} if job and ready else {},
        searched=((job.result or {}).get("searched") or []) if job and ready else [],
        protected=((job.result or {}).get("protected") or []) if job and ready else [],
        segmentation_url=storage.presign(_key(photo, OUTPUTS["segmentation"])) if ready else None,
        disabled_classes=photo.disabled_classes or [], masks_version=photo.masks_version,
        set_table=bool(ready and job and photo.area_type == AreaType.MESAS
                       and any(isinstance(c, dict) and c.get("max_score", 0) >= SET_TABLE_SCORE
                               for n, c in ((job.result or {}).get("classes") or {}).items() if n in SET_TABLE)),
        error="No se pudo procesar la foto. Bórrala y súbela de nuevo." if photo.status == PhotoStatus.FAILED else None,
    )


def _last_jobs(db: Session, ids: list[uuid.UUID]) -> dict[uuid.UUID, AiJob]:
    jobs = db.scalars(select(AiJob).where(AiJob.ref_id.in_(ids), AiJob.kind == AiJobKind.PREPROCESS).order_by(AiJob.created_at))
    return {j.ref_id: j for j in jobs}


def _photo(db: Session, user: User, location_id: uuid.UUID, photo_id: uuid.UUID) -> LocationPhoto:
    photo = db.scalar(select(LocationPhoto).where(LocationPhoto.id == photo_id, LocationPhoto.location_id == location_id,
                                                  LocationPhoto.tenant_id == user.tenant_id, LocationPhoto.archived_at.is_(None)))
    if photo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Foto no encontrada")
    return photo


@router.post("/{id}/photos", response_model=PhotoOut, status_code=status.HTTP_201_CREATED,
             summary="Sube foto del área del salón y genera mapas de profundidad (Depth-Map)",
             responses={413: {"description": "Más de 25 MB"}, 422: {"description": "Formato o resolución no aceptados (P-30)"},
                        503: {"description": "Almacenamiento no disponible"}})
def upload_location_photo(id: uuid.UUID, file: UploadFile = File(...), area_type: AreaType = Form(...),
                          label: PlainText | None = Form(default=None, max_length=120),
                          user: User = Depends(crm_user), db: Session = Depends(get_db)):
    location = get_location(db, user, id)
    data = file.file.read(images.MAX_BYTES + 1)
    if len(data) > images.MAX_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "La foto pesa más de 25 MB")
    try:
        jpeg, _size = images.normalize(data)
    except images.PhotoError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))

    photo = LocationPhoto(id=uuid.uuid4(), tenant_id=user.tenant_id, location_id=location.id, area_type=area_type,
                          label=(label or "").strip() or None, raw_photo_url="", status=PhotoStatus.PROCESSING)
    raw_key = _key(photo, "raw.jpg")
    photo.raw_photo_url = storage.uri(raw_key)
    try:
        storage.put(raw_key, jpeg, "image/jpeg")
    except Exception:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "El almacenamiento de fotos no responde; intenta de nuevo")
    db.add(photo)
    db.flush()
    job = _enqueue(db, photo)
    db.commit()
    db.refresh(photo)
    return _out(photo, job)


def _enqueue(db: Session, photo: LocationPhoto) -> AiJob:
    """Encola el pre-proceso con la zona (vocabulario) y las clases apagadas a mano."""
    ttl = storage.URL_TTL_SECONDS
    photo.status = PhotoStatus.PROCESSING
    job = ai.submit(db, AiJobKind.PREPROCESS, {
        "photo_id": str(photo.id), "area_type": photo.area_type.value, "disabled_classes": photo.disabled_classes or [],
        "source_url": storage.presign(storage.key_of(photo.raw_photo_url), "pipeline", "get", ttl),
        "uploads": {k: storage.presign(_key(photo, name), "pipeline", "put", ttl) for k, name in OUTPUTS.items()},
    }, tenant_id=photo.tenant_id, ref_id=photo.id)
    if job.status == AiJobStatus.FAILED:  # la cola no respondió: la foto queda guardada y marcada
        photo.status = PhotoStatus.FAILED
    return job


class ReprocessIn(BaseModel):
    disabled_classes: list[PlainText] = Field(default=[], max_length=20)


@router.post("/{id}/photos/{photo_id}/reprocess", response_model=PhotoOut, status_code=status.HTTP_202_ACCEPTED,
             summary="Corrección manual: apaga clases mal detectadas y vuelve a procesar la foto (solo ADMIN)")
def reprocess_location_photo(id: uuid.UUID, photo_id: uuid.UUID, body: ReprocessIn, user: User = Depends(admin_user),
                             db: Session = Depends(get_db)):
    photo = db.scalar(select(LocationPhoto).where(LocationPhoto.id == photo_id, LocationPhoto.location_id == id,
                                                  LocationPhoto.tenant_id == user.tenant_id, LocationPhoto.archived_at.is_(None))
                      .with_for_update())
    if photo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Foto no encontrada")
    if photo.status == PhotoStatus.PROCESSING:
        raise HTTPException(status.HTTP_409_CONFLICT, "La foto todavía se está procesando")
    job = _last_jobs(db, [photo.id]).get(photo.id)
    allowed = set(((job.result or {}).get("searched") or []) if job else []) | set(photo.disabled_classes or [])
    unknown = sorted(set(body.disabled_classes) - allowed)
    if unknown:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Clases que no son de esta zona: {', '.join(unknown)}")
    photo.disabled_classes = sorted(set(body.disabled_classes))
    job = _enqueue(db, photo)
    db.commit()
    db.refresh(photo)
    return _out(photo, job)


@router.get("/{id}/photos", response_model=list[PhotoOut], summary="Fotos base del recinto por zona (A09)")
def list_location_photos(id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    get_location(db, user, id)
    photos = db.scalars(select(LocationPhoto).where(LocationPhoto.location_id == id, LocationPhoto.tenant_id == user.tenant_id,
                                                    LocationPhoto.archived_at.is_(None)).order_by(LocationPhoto.area_type, LocationPhoto.created_at)).all()
    for photo in photos:
        if photo.status == PhotoStatus.PROCESSING and ai.expire(db, photo.id, AiJobKind.PREPROCESS):
            photo.status = PhotoStatus.FAILED
            db.commit()
    jobs = _last_jobs(db, [p.id for p in photos])
    return [_out(p, jobs.get(p.id)) for p in photos]


@router.delete("/{id}/photos/{photo_id}", status_code=status.HTTP_204_NO_CONTENT,
               summary="Quita una foto: se archiva si ya se usó en renders, si no se borra (solo ADMIN)")
def delete_location_photo(id: uuid.UUID, photo_id: uuid.UUID, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    photo = _photo(db, user, id, photo_id)
    used = db.scalar(select(AIRenderCache.id).where(AIRenderCache.selected_items_json["location_photo_id"].astext == str(photo.id)).limit(1))
    if used:
        photo.archived_at = clock.now_utc()  # los renders que la usaron siguen teniendo su origen
    else:
        keys = [storage.key_of(photo.raw_photo_url)] + [_key(photo, n) for n in OUTPUTS.values()]
        db.delete(photo)
        try:
            storage.delete(keys)
        except Exception:
            pass  # shortcut: un archivo huérfano en el almacenamiento no afecta al usuario; limpiar con un barrido si crece
    db.commit()


def _apply_preprocess(db: Session, job: AiJob) -> None:
    photo = db.get(LocationPhoto, job.ref_id)
    if photo is None or photo.tenant_id != job.tenant_id:
        return  # la foto se borró mientras se procesaba
    if job.status == AiJobStatus.DONE:
        photo.depth_map_url = storage.uri(_key(photo, OUTPUTS["depth"]))
        photo.segmentation_url = storage.uri(_key(photo, OUTPUTS["segmentation"]))
        photo.status = PhotoStatus.READY
        photo.masks_version += 1  # máscaras nuevas: los renders en caché con las anteriores ya no aplican (Sprint 6)
    else:
        photo.status = PhotoStatus.FAILED


RESULT_HANDLERS[AiJobKind.PREPROCESS] = _apply_preprocess
