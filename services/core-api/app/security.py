"""Autenticación por tenant (SRS §6 Fase 1 "Multi-tenant") · DEC P-4: JWT con tenant_id.

DEC 12/11/2026 (Paso 0): la web usa una cookie httpOnly + SameSite=Strict con el JWT y protección CSRF por doble envío
firmado (cookie legible `salon_csrf` = HMAC del JWT, que la web repite en `X-CSRF-Token` en cada petición que modifica).
El encabezado `Authorization: Bearer` sigue para clientes que no son navegador (app móvil, pruebas); no lleva CSRF.
"""
import hashlib
import hmac
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import COOKIE_SECURE, JWT_EXPIRE_MINUTES, JWT_SECRET
from app.db import get_db
from app.models import User, UserRole

ALGORITHM = "HS256"
bearer = HTTPBearer(auto_error=False)
SESSION_COOKIE = "salon_session"
CSRF_COOKIE = "salon_csrf"
CSRF_HEADER = "X-CSRF-Token"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


BCRYPT_MAX_BYTES = 72  # bcrypt 5 rechaza contraseñas más largas (antes las truncaba)
# Hash de relleno: un correo que no existe tarda lo mismo que uno que sí (sin enumerar usuarios por tiempo)
_DUMMY_HASH = bcrypt.hashpw(b"relleno-sin-usuario", bcrypt.gensalt())


def check_password_length(password: str) -> str:
    if len(password.encode()) > BCRYPT_MAX_BYTES:
        raise ValueError(f"La contraseña admite hasta {BCRYPT_MAX_BYTES} bytes")
    return password


def hash_password(password: str) -> str:
    return bcrypt.hashpw(check_password_length(password).encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str | None) -> bool:
    data = password.encode()[:BCRYPT_MAX_BYTES]  # más largas nunca coinciden: se guardaron con ≤ 72 bytes
    if password_hash is None:
        bcrypt.checkpw(data, _DUMMY_HASH)
        return False
    return len(password.encode()) <= BCRYPT_MAX_BYTES and bcrypt.checkpw(data, password_hash.encode())


MFA_TOKEN_MINUTES = 5


def create_token(user: User, purpose: str = "session", mfa: bool = False) -> str:
    """purpose "session": sesión normal; "mfa": token intermedio entre la contraseña y el código TOTP (no da acceso)."""
    minutes = MFA_TOKEN_MINUTES if purpose == "mfa" else JWT_EXPIRE_MINUTES
    exp = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    tenant = str(user.tenant_id) if user.tenant_id else None  # PLATFORM_OWNER: sin tenant
    payload = {"sub": str(user.id), "tenant_id": tenant, "role": user.role.value, "exp": exp, "purpose": purpose, "mfa": mfa,
               "sv": user.session_version or 0}
    return jwt.encode(payload, JWT_SECRET, algorithm=ALGORITHM)


def csrf_for(token: str) -> str:
    """Token CSRF atado a la sesión: no se puede fabricar sin JWT_SECRET (evita que una cookie plantada sirva)."""
    return hmac.new(JWT_SECRET.encode(), b"csrf:" + token.encode(), hashlib.sha256).hexdigest()


def set_session(response: Response, token: str) -> None:
    common = {"max_age": JWT_EXPIRE_MINUTES * 60, "path": "/", "samesite": "strict", "secure": COOKIE_SECURE}
    response.set_cookie(SESSION_COOKIE, token, httponly=True, **common)
    response.set_cookie(CSRF_COOKIE, csrf_for(token), httponly=False, **common)  # la web la lee y la repite en el encabezado


def clear_session(response: Response) -> None:
    for name in (SESSION_COOKIE, CSRF_COOKIE):
        response.delete_cookie(name, path="/", samesite="strict", secure=COOKIE_SECURE)


def session_token(request: Request, creds: HTTPAuthorizationCredentials | None) -> str | None:
    """Bearer (sin CSRF) o cookie de sesión (con CSRF en los métodos que modifican)."""
    if creds is not None:
        return creds.credentials
    token = request.cookies.get(SESSION_COOKIE)
    if token and request.method not in SAFE_METHODS:
        sent = request.headers.get(CSRF_HEADER, "")
        if not hmac.compare_digest(sent.encode(), csrf_for(token).encode()):  # bytes: un encabezado no ASCII da 403, no 500
            raise HTTPException(status.HTTP_403_FORBIDDEN, {"code": "CSRF_FAILED", "message": "La sesión no pudo verificarse. Recarga la página."})
    return token


def current_user(request: Request, creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    unauthorized = HTTPException(status.HTTP_401_UNAUTHORIZED, "No autenticado", headers={"WWW-Authenticate": "Bearer"})
    token = session_token(request, creds)
    if token is None:
        raise unauthorized
    expired = False
    try:
        try:
            payload = jwt.decode(token, JWT_SECRET, algorithms=[ALGORITHM], options={"require": ["exp", "sub"]})
        except jwt.ExpiredSignatureError:  # vencido pero nuestro: solo sirve para decir si además la cuenta se revocó
            payload = jwt.decode(token, JWT_SECRET, algorithms=[ALGORITHM], options={"require": ["exp", "sub"], "verify_exp": False})
            expired = True
        if payload.get("purpose", "session") != "session":  # p. ej. el token intermedio del segundo paso (TOTP)
            raise unauthorized
        user = db.get(User, uuid.UUID(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise unauthorized
    revoked = user is not None and payload.get("sv", 0) != (user.session_version or 0)
    # La app de recepción borra sus listas con este código. En los demás roles session_version también sube al cerrar
    # sesión en el portal, y eso no debe cerrar la puerta de un iPad a media fiesta.
    if user is None or (revoked and user.role == UserRole.WORKER):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, {"code": "SESSION_REVOKED", "message": "Tu sesión ya no es válida. Vuelve a entrar."}, headers=unauthorized.headers)
    # El tenant del token debe seguir siendo el del usuario
    if expired or revoked or (str(user.tenant_id) if user.tenant_id else None) != payload.get("tenant_id"):
        raise unauthorized
    request.state.mfa = bool(payload.get("mfa"))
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
# MrM 24/12/2026: la puerta es lo único que abre un trabajador; events_visible_to lo limita al evento del día
door_user = require_roles(UserRole.ADMIN, UserRole.SALES, UserRole.WORKER)
# DEC 06/11/2026: dueño de la plataforma (crea tenants, módulos, límites y procesamiento IA)
platform_session = require_roles(UserRole.PLATFORM_OWNER)


def platform_owner(request: Request, user: User = Depends(platform_session)) -> User:
    """DEC 12/11/2026: el panel exige la verificación en dos pasos activa y una sesión que pasó por el código."""
    if not user.totp_enabled:
        raise HTTPException(status.HTTP_403_FORBIDDEN, {"code": "TOTP_SETUP_REQUIRED", "message": "Activa la verificación en dos pasos para usar el panel"})
    if not getattr(request.state, "mfa", False):
        raise HTTPException(status.HTTP_403_FORBIDDEN, {"code": "TOTP_REQUIRED", "message": "Vuelve a iniciar sesión con tu código de verificación"})
    return user
