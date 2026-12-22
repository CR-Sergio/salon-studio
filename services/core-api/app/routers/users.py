from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User, UserRole
from app.schemas import UserOut
from app.security import crm_user

router = APIRouter(prefix="/api/v1/users", tags=["Usuarios"])


@router.get("", response_model=list[UserOut], summary="Usuarios del tenant (filtro 'Vendedor' del Kanban, A02)")
def list_users(user: User = Depends(crm_user), db: Session = Depends(get_db)):
    staff = (UserRole.ADMIN, UserRole.SALES)
    return db.scalars(select(User).where(User.tenant_id == user.tenant_id, User.role.in_(staff)).order_by(User.full_name)).all()
