import uuid

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import JWT_SECRET
from app.db import get_db
from app import modules, ratelimit, totp
from app.models import Tenant, User, UserRole
from app.schemas import LoginIn, MeOut, TenantPlanOut, TokenOut, TotpCodeIn, TotpEnabledOut, TotpLoginIn, TotpSetupIn, TotpSetupOut
from app.security import ALGORITHM, bearer, clear_session, create_token, current_user, platform_session, set_session, verify_password
from app.tenant_settings import brand_of, event_types_of, settings_of, stage_labels_of

router = APIRouter(prefix="/api/v1/auth", tags=["Autenticación"])
NATIVE_HEADER = "X-Client-Type"  # "native": la app móvil (y las pruebas) reciben el token en el cuerpo


def _session(request: Request, response: Response, user: User, mfa: bool = False) -> TokenOut:
    token = create_token(user, mfa=mfa)
    set_session(response, token)  # DEC 12/11/2026: la web solo usa la cookie httpOnly y nunca ve el token
    ratelimit.remember_success(user.email, ratelimit.client_ip(request))  # solo tras la autenticación completa
    native = request.headers.get(NATIVE_HEADER, "").lower() == "native"
    return TokenOut(access_token=token if native else None)


def _locked_user(db: Session, user_id: uuid.UUID) -> User | None:
    """La fila del usuario con FOR UPDATE: dos códigos en paralelo no burlan el bloqueo ni repiten un código."""
    return db.get(User, user_id, with_for_update=True, populate_existing=True)


@router.post("/login", response_model=TokenOut, summary="Inicia sesión (cookie httpOnly); pide el código TOTP si está activo")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    email = body.email.lower()
    ip = ratelimit.client_ip(request)
    keys = [f"login:email-ip:{email}:{ip}", f"login:email:{email}"]
    ratelimit.check(keys[0], ratelimit.LOGIN_PER_EMAIL_IP)
    if not ratelimit.is_known(email, ip):  # el tope por cuenta no deja fuera al dueño desde donde ya entró
        ratelimit.check(keys[1], ratelimit.LOGIN_PER_EMAIL)
    if not ratelimit.is_shared(ip):  # la IP compartida del proxy local no se usa para bloquear a todos
        keys.append(f"login:ip:{ip}")
        ratelimit.check(keys[-1], ratelimit.LOGIN_PER_IP)
    user = db.scalar(select(User).where(User.email == email))
    if not verify_password(body.password, user.password_hash if user else None):  # mismo tiempo exista o no
        ratelimit.fail(*keys)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Correo o contraseña incorrectos")
    if user.totp_enabled:  # DEC 12/11/2026: segundo paso, sin sesión todavía
        return TokenOut(mfa_required=True, mfa_token=create_token(user, purpose="mfa"))
    return _session(request, response, user)


@router.post("/login/totp", response_model=TokenOut, summary="Segundo paso: código TOTP o de respaldo (DEC 12/11/2026)")
def login_totp(body: TotpLoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    invalid = HTTPException(status.HTTP_401_UNAUTHORIZED, "La verificación venció. Vuelve a iniciar sesión.")
    try:
        payload = jwt.decode(body.mfa_token, JWT_SECRET, algorithms=[ALGORITHM], options={"require": ["exp", "sub"]})
        user_id = uuid.UUID(payload["sub"]) if payload.get("purpose") == "mfa" else None
    except (jwt.PyJWTError, KeyError, ValueError):
        raise invalid
    if user_id is None:
        raise invalid
    ratelimit.check(f"totp:{user_id}", ratelimit.TOTP_PER_USER)
    user = _locked_user(db, user_id)
    if user is None or not user.totp_enabled or payload.get("sv", 0) != (user.session_version or 0):
        raise invalid
    try:
        totp.verify(user, body.code)
    except HTTPException:
        ratelimit.fail(f"totp:{user_id}")
        raise
    finally:
        db.commit()  # guarda el paso usado, el respaldo gastado o el contador de fallos
    return _session(request, response, user, mfa=True)


@router.post("/logout", status_code=204, summary="Cierra la sesión: borra las cookies e invalida los tokens emitidos")
def logout(request: Request, creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)):
    response = Response(status_code=204)
    clear_session(response)
    try:
        user = current_user(request, creds, db)
    except HTTPException:
        return response  # sin sesión válida (o sin CSRF): solo se borran las cookies
    if user.role != UserRole.WORKER:  # varios iPads comparten la cuenta de recepción: salir en uno no cierra las otras puertas
        user.session_version = (user.session_version or 0) + 1  # DEC 12/11/2026: revoca los JWT anteriores
    db.commit()  # la IP conocida se conserva: cerrar sesión no debe exponer al dueño al tope por cuenta
    return response


@router.post("/totp/setup", response_model=TotpSetupOut, summary="PLATFORM_OWNER: genera un secreto TOTP pendiente y su QR (DEC 12/11/2026)")
def totp_setup(request: Request, body: TotpSetupIn | None = None, user: User = Depends(platform_session), db: Session = Depends(get_db)):
    user = _locked_user(db, user.id)
    if user.totp_enabled:
        # Cambiarlo pide una sesión que pasó por el código y un código vigente; el activo sigue hasta confirmar el nuevo
        if not getattr(request.state, "mfa", False):
            raise HTTPException(status.HTTP_403_FORBIDDEN, {"code": "TOTP_REQUIRED", "message": "Vuelve a iniciar sesión con tu código de verificación"})
        if body is None or not body.current_code:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, {"code": "TOTP_CODE_REQUIRED", "message": "Escribe tu código actual para cambiar la verificación"})
        try:
            totp.verify(user, body.current_code)
        finally:
            db.commit()
    out = totp.start_setup(user)
    db.commit()
    return out


@router.post("/totp/enable", response_model=TotpEnabledOut, summary="PLATFORM_OWNER: confirma el código del secreto nuevo y entrega los códigos de respaldo")
def totp_enable(body: TotpCodeIn, request: Request, response: Response, user: User = Depends(platform_session), db: Session = Depends(get_db)):
    user = _locked_user(db, user.id)
    if not user.totp_pending_enc:
        raise HTTPException(status.HTTP_409_CONFLICT, "Primero genera el código QR")
    try:
        totp.verify(user, body.code, pending=True)
    finally:
        db.commit()
    codes = totp.activate_pending(user)
    user.session_version = (user.session_version or 0) + 1  # las sesiones de antes dejan de valer
    db.commit()
    ratelimit.forget(user.email)
    token = _session(request, response, user, mfa=True)  # la sesión actual queda verificada
    return TotpEnabledOut(access_token=token.access_token, backup_codes=codes)


def me_out(db: Session, user: User) -> MeOut:
    tenant = db.get(Tenant, user.tenant_id) if user.tenant_id else None
    plan = None
    if tenant:
        s, staff = settings_of(db, tenant.id), user.role in (UserRole.ADMIN, UserRole.SALES)  # las etapas de venta y el plan no son del anfitrión ni del trabajador
        plan = TenantPlanOut(
            id=tenant.id, name=tenant.name, timezone=tenant.timezone,
            modules=modules.effective(tenant), contracted_modules=modules.contracted(tenant) if staff else [],
            limits={k: getattr(tenant, k) for k in ("max_renders_month", "max_users", "max_locations", "max_whatsapp_month")} if staff else {},
            brand=brand_of(tenant, s), event_types=event_types_of(s), stage_labels=stage_labels_of(s) if staff else {},
        )
    return MeOut.model_validate(user).model_copy(update={"tenant": plan})


@router.get("/me", response_model=MeOut, summary="Usuario autenticado con los módulos de su plan (DEC)")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return me_out(db, user)


me_router = APIRouter(prefix="/api/v1", tags=["Autenticación"])


@me_router.get("/me", response_model=MeOut, summary="Usuario autenticado con los módulos de su plan (DEC)")
def me_alias(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return me_out(db, user)
