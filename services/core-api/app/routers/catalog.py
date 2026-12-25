"""Catálogo de banquetes, servicios y decoración · SRS §4 DECORATION_CATALOG, §6 Fase 1 · DEC P-7, P-8 · A08.

Operativo §1.1: el Administrador configura el catálogo; el Ejecutivo lo consulta para cotizar.
"""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import CatalogCategory, DecorationCatalog, User
from app.schemas import CatalogItemIn, CatalogItemOut, CatalogItemUpdate, PlainText
from app.security import admin_user, crm_user

router = APIRouter(prefix="/api/v1/catalog/items", tags=["Catálogo"])


def _get(db: Session, user: User, item_id: uuid.UUID) -> DecorationCatalog:
    item = db.scalar(select(DecorationCatalog).where(DecorationCatalog.id == item_id, DecorationCatalog.tenant_id == user.tenant_id))
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Insumo no encontrado")
    return item


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Ya existe un insumo con ese SKU")


@router.get("", response_model=list[CatalogItemOut], summary="Insumos del catálogo del tenant")
def list_items(
    category: CatalogCategory | None = None,
    available_in_quoter: bool | None = None,
    q: PlainText | None = None,
    user: User = Depends(crm_user),
    db: Session = Depends(get_db),
):
    query = select(DecorationCatalog).where(DecorationCatalog.tenant_id == user.tenant_id, DecorationCatalog.archived_at.is_(None))
    if category:
        query = query.where(DecorationCatalog.category == category)
    if available_in_quoter is not None:
        query = query.where(DecorationCatalog.available_in_quoter == available_in_quoter)
    if q:
        query = query.where(or_(DecorationCatalog.item_name.ilike(f"%{q}%"), DecorationCatalog.sku.ilike(f"%{q}%")))
    return db.scalars(query.order_by(DecorationCatalog.category, DecorationCatalog.item_name)).all()


@router.get("/{item_id}", response_model=CatalogItemOut, summary="Detalle de un insumo (incluye archivados)")
def get_item(item_id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    return _get(db, user, item_id)


@router.post("", response_model=CatalogItemOut, status_code=status.HTTP_201_CREATED, summary="Alta de insumo (solo ADMIN)")
def create_item(body: CatalogItemIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    item = DecorationCatalog(**body.model_dump(), tenant_id=user.tenant_id)
    db.add(item)
    _commit(db)
    _process_texture(db, item)
    return item


@router.patch("/{item_id}", response_model=CatalogItemOut, summary="Edita un insumo (solo ADMIN)")
def update_item(item_id: uuid.UUID, body: CatalogItemUpdate, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    item = _get(db, user, item_id)
    if item.archived_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "El insumo está archivado")
    data = body.model_dump(exclude_unset=True)
    required = {"category", "item_name", "unit_price", "sku", "charge_unit", "available_in_quoter"}
    if any(data.get(k) is None for k in required & data.keys()):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Los campos obligatorios no pueden quedar vacíos")
    texture_changed = "texture_sample_url" in data and data["texture_sample_url"] != item.texture_sample_url
    for key, value in data.items():
        setattr(item, key, value)
    _commit(db)
    if texture_changed:
        _process_texture(db, item)
    return item


def _process_texture(db: Session, item: DecorationCatalog) -> None:
    """P-27 (Sprint 6): al dar de alta o cambiar la textura se encolan su parche y su embedding. Si la IA no está
    disponible el insumo igual se guarda; el render la procesará al usarla."""
    from app.routers.renders import submit_embedding

    try:
        submit_embedding(db, item)
        db.commit()
    except Exception:  # noqa: BLE001 — el catálogo nunca falla por la cola de IA
        db.rollback()


@router.delete(
    "/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Archiva un insumo (solo ADMIN). No se borra: las cotizaciones lo referencian (DEC)",
)
def archive_item(item_id: uuid.UUID, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    item = _get(db, user, item_id)
    if item.archived_at is None:
        item.archived_at = datetime.now(timezone.utc)
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
