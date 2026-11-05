from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app import modules
from app.models import Tenant, User
from app.schemas import LoginIn, MeOut, TenantPlanOut, TokenOut
from app.security import create_token, current_user, verify_password

router = APIRouter(prefix="/api/v1/auth", tags=["Autenticación"])


@router.post("/login", response_model=TokenOut, summary="Inicia sesión y devuelve un token con el tenant del usuario")
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Correo o contraseña incorrectos")
    return TokenOut(access_token=create_token(user))


def me_out(db: Session, user: User) -> MeOut:
    tenant = db.get(Tenant, user.tenant_id) if user.tenant_id else None
    plan = None
    if tenant:
        plan = TenantPlanOut(
            id=tenant.id, name=tenant.name, timezone=tenant.timezone,
            modules=modules.effective(tenant), contracted_modules=modules.contracted(tenant),
            limits={k: getattr(tenant, k) for k in ("max_renders_month", "max_users", "max_locations", "max_whatsapp_month")},
        )
    return MeOut.model_validate(user).model_copy(update={"tenant": plan})


@router.get("/me", response_model=MeOut, summary="Usuario autenticado con los módulos de su plan (DEC)")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return me_out(db, user)


me_router = APIRouter(prefix="/api/v1", tags=["Autenticación"])


@me_router.get("/me", response_model=MeOut, summary="Usuario autenticado con los módulos de su plan (DEC)")
def me_alias(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return me_out(db, user)
