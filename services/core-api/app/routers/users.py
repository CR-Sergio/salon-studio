import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import modules
from app.db import get_db
from app.models import CheckIn, Module, User, UserRole
from app.schemas import UserOut, WorkerIn, WorkerPatch
from app.security import admin_user, crm_user, hash_password

router = APIRouter(prefix="/api/v1/users", tags=["Usuarios"])
workers = APIRouter(prefix="/api/v1/users/workers", tags=["Usuarios"], dependencies=[Depends(modules.require_module(Module.CHECKIN_QR))])
MAX_WORKERS = 50


@router.get("", response_model=list[UserOut], summary="Usuarios del tenant (filtro 'Vendedor' del Kanban, A02)")
def list_users(user: User = Depends(crm_user), db: Session = Depends(get_db)):
    staff = (UserRole.ADMIN, UserRole.SALES)
    return db.scalars(select(User).where(User.tenant_id == user.tenant_id, User.role.in_(staff)).order_by(User.full_name)).all()


# ---------- trabajadores de recepción (MrM 24/12/2026): los administra el salón y no cuentan en los usuarios del plan ----------
def _worker(db: Session, admin: User, worker_id: uuid.UUID) -> User:
    worker = db.scalar(select(User).where(User.id == worker_id, User.tenant_id == admin.tenant_id, User.role == UserRole.WORKER).with_for_update())
    if worker is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Trabajador no encontrado")
    return worker


def _save(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, {"code": "EMAIL_TAKEN", "message": "Ese correo ya tiene una cuenta. Usa otro"})


@workers.get("", response_model=list[UserOut], summary="Trabajadores de recepción del salón (solo ADMIN)")
def list_workers(user: User = Depends(admin_user), db: Session = Depends(get_db)):
    return db.scalars(select(User).where(User.tenant_id == user.tenant_id, User.role == UserRole.WORKER).order_by(User.full_name, User.id)).all()


@workers.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED, summary="Da de alta a un trabajador de recepción (solo ADMIN)")
def create_worker(body: WorkerIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    modules.lock_tenant(db, user.tenant_id)
    if db.scalar(select(func.count()).select_from(User).where(User.tenant_id == user.tenant_id, User.role == UserRole.WORKER)) >= MAX_WORKERS:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Un salón puede tener hasta {MAX_WORKERS} trabajadores. Quita uno que ya no uses")
    worker = User(tenant_id=user.tenant_id, email=body.email.lower(), full_name=body.full_name, role=UserRole.WORKER, password_hash=hash_password(body.password))
    db.add(worker)
    _save(db)
    return worker


@workers.patch("/{worker_id}", response_model=UserOut, summary="Cambia nombre, correo o contraseña de un trabajador (solo ADMIN)")
def update_worker(worker_id: uuid.UUID, body: WorkerPatch, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    worker = _worker(db, user, worker_id)
    email = (body.email or worker.email).lower()
    if body.password or email != worker.email:
        worker.session_version = (worker.session_version or 0) + 1  # los iPads con la clave vieja quedan fuera; sus entradas pendientes no se pierden
    worker.email, worker.full_name = email, body.full_name or worker.full_name
    if body.password:
        worker.password_hash = hash_password(body.password)
    _save(db)
    return worker


@workers.delete("/{worker_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Quita a un trabajador; las entradas que registró se conservan (solo ADMIN)")
def delete_worker(worker_id: uuid.UUID, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    mine = User.id == worker_id, User.tenant_id == user.tenant_id, User.role == UserRole.WORKER
    # las entradas antes que la cuenta, como quien anula: si no, las dos se esperan entre sí
    db.execute(select(CheckIn.id).where(or_(CheckIn.user_id == worker_id, CheckIn.voided_by == worker_id), exists().where(*mine)).order_by(CheckIn.id).with_for_update())
    db.delete(_worker(db, user, worker_id))
    db.commit()
