"""Autenticación por tenant (SRS §6 Fase 1 "Multi-tenant") · DEC P-4: JWT con tenant_id."""
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import JWT_EXPIRE_MINUTES, JWT_SECRET
from app.db import get_db
from app.models import User, UserRole

ALGORITHM = "HS256"
bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode(), password_hash.encode())


def create_token(user: User) -> str:
    exp = datetime.now(timezone.utc) + timedelta(minutes=JWT_EXPIRE_MINUTES)
    tenant = str(user.tenant_id) if user.tenant_id else None  # PLATFORM_OWNER: sin tenant
    payload = {"sub": str(user.id), "tenant_id": tenant, "role": user.role.value, "exp": exp}
    return jwt.encode(payload, JWT_SECRET, algorithm=ALGORITHM)


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    unauthorized = HTTPException(status.HTTP_401_UNAUTHORIZED, "No autenticado", headers={"WWW-Authenticate": "Bearer"})
    if creds is None:
        raise unauthorized
    try:
        payload = jwt.decode(creds.credentials, JWT_SECRET, algorithms=[ALGORITHM])
        user = db.get(User, uuid.UUID(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise unauthorized
    # El tenant del token debe seguir siendo el del usuario
    if user is None or (str(user.tenant_id) if user.tenant_id else None) != payload.get("tenant_id"):
        raise unauthorized
    return user


def require_roles(*roles: UserRole):
    def check(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Tu rol no tiene acceso a este módulo")
        return user

    return check


# Operativo §1.1: el CRM es del Administrador y del Ejecutivo de Ventas, no del Anfitrión
crm_user = require_roles(UserRole.ADMIN, UserRole.SALES)
admin_user = require_roles(UserRole.ADMIN)
# DEC 06/11/2026: dueño de la plataforma (crea tenants, módulos, límites y procesamiento IA)
platform_owner = require_roles(UserRole.PLATFORM_OWNER)
