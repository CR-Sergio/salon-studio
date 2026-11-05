"""Recintos · SRS §4 LOCATIONS (geo_coordinates PostGIS) · Operativo §5 Fase A "Alta de salones" · DEC P-2.

Las fotos de cada recinto (POST /locations/{id}/photos) están en routers/photos.py (Fase 2 · Sprint 5).
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Location, User
from app.modules import check_count_limit, lock_tenant
from app.schemas import LocationIn, LocationOut, LocationUpdate
from app.security import admin_user, crm_user

router = APIRouter(prefix="/api/v1/locations", tags=["Recintos"])
MEASURES = ("banquet_capacity", "cocktail_capacity", "area_m2", "length_m", "width_m")  # DEC · A09


def _get(db: Session, user: User, location_id: uuid.UUID) -> Location:
    loc = db.scalar(select(Location).where(Location.id == location_id, Location.tenant_id == user.tenant_id))
    if loc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Recinto no encontrado")
    return loc


def _point(lat: float | None, lng: float | None):
    if (lat is None) != (lng is None):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Latitud y longitud van juntas")
    return None if lat is None else func.ST_GeogFromText(f"SRID=4326;POINT({lng} {lat})")


def _save(db: Session, loc: Location) -> Location:
    db.commit()
    db.refresh(loc)  # recalcula lat/lng desde PostGIS
    return loc


@router.get("", response_model=list[LocationOut], summary="Recintos del tenant")
def list_locations(user: User = Depends(crm_user), db: Session = Depends(get_db)):
    return db.scalars(select(Location).where(Location.tenant_id == user.tenant_id).order_by(Location.name)).all()


@router.get("/{location_id}", response_model=LocationOut, summary="Detalle de un recinto")
def get_location(location_id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    return _get(db, user, location_id)


@router.post("", response_model=LocationOut, status_code=status.HTTP_201_CREATED, summary="Alta de recinto (solo ADMIN)")
def create_location(body: LocationIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    tenant = lock_tenant(db, user.tenant_id)  # cuenta y alta en fila (límite del plan)
    count = db.scalar(select(func.count()).select_from(Location).where(Location.tenant_id == user.tenant_id))
    check_count_limit(count, tenant.max_locations, "recintos")  # DEC: límite del plan
    data = body.model_dump(exclude={"lat", "lng"})
    loc = Location(**data, geo_coordinates=_point(body.lat, body.lng), tenant_id=user.tenant_id)
    db.add(loc)
    return _save(db, loc)


@router.patch("/{location_id}", response_model=LocationOut, summary="Edita un recinto (solo ADMIN)")
def update_location(location_id: uuid.UUID, body: LocationUpdate, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    loc = _get(db, user, location_id)
    data = body.model_dump(exclude_unset=True)
    if "name" in data:
        if data["name"] is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "El nombre no puede quedar vacío")
        loc.name = data["name"]
    for key in ("address", *MEASURES):
        if key in data:
            setattr(loc, key, data[key])
    if "lat" in data or "lng" in data:
        loc.geo_coordinates = _point(data.get("lat"), data.get("lng"))
    return _save(db, loc)
