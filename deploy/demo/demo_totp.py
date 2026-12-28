"""Saltarse la verificación en dos pasos del dueño de la plataforma, solo en la demo (MrM, 28/12/2026).

El producto no tiene esta puerta: la ruta y el permiso se agregan aquí, y el botón solo se compila con
NEXT_PUBLIC_DEMO_SKIP_TOTP=1 (deploy/demo/Dockerfile). La contraseña se sigue pidiendo.
"""
import uuid

import jwt
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import JWT_SECRET
from app.db import get_db
from app.models import User, UserRole
from app.routers import auth
from app.schemas import MeOut, TokenOut
from app.security import ALGORITHM, bearer, current_user, platform_owner, platform_session

router = APIRouter(prefix="/api/v1/auth", tags=["Demo"])


class SkipIn(BaseModel):
    mfa_token: str | None = Field(None, max_length=2000)  # al entrar, si alguien ya activó el código en la demo


@router.post("/totp/skip", response_model=TokenOut)
def skip(body: SkipIn, request: Request, response: Response, creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)):
    user = _after_password(body.mfa_token, db) if body.mfa_token else current_user(request, creds, db)
    if user.role != UserRole.PLATFORM_OWNER:
        raise HTTPException(403, "Tu rol no tiene acceso a este módulo")
    return auth._session(request, response, user, mfa=True)


def _after_password(mfa_token: str, db: Session) -> User:
    """El dueño del token que da /auth/login cuando la contraseña es correcta."""
    try:
        payload = jwt.decode(mfa_token, JWT_SECRET, algorithms=[ALGORITHM], options={"require": ["exp", "sub"]})
        user = db.get(User, uuid.UUID(payload["sub"])) if payload.get("purpose") == "mfa" else None
    except (jwt.PyJWTError, KeyError, ValueError):
        user = None
    if user is None or payload.get("sv", 0) != (user.session_version or 0):
        raise HTTPException(401, "La verificación venció. Vuelve a iniciar sesión.")
    return user


@router.get("/me", response_model=MeOut)
def me(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Una sesión que se saltó el paso se ve como verificada: el panel abre también al recargar."""
    out = auth.me_out(db, user)
    return out.model_copy(update={"totp_enabled": out.totp_enabled or request.state.mfa})


def _verified_or_skipped(request: Request, user: User = Depends(platform_session)) -> User:
    if not request.state.mfa:
        raise HTTPException(403, {"code": "TOTP_REQUIRED", "message": "Vuelve a iniciar sesión con tu código de verificación"})
    return user


def install(app: FastAPI) -> None:
    app.router.routes[:0] = router.routes  # antes que /auth/me del producto
    app.dependency_overrides[platform_owner] = _verified_or_skipped
