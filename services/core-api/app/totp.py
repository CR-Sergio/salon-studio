"""Verificación en dos pasos (TOTP, RFC 6238) del PLATFORM_OWNER · DEC 12/11/2026 (Paso 0).

El secreto se guarda cifrado con Fernet (misma llave AI_CREDENTIALS_KEY de P-22). Un código aceptado no se vuelve a
aceptar (se guarda su paso de 30 s). Los códigos de respaldo son de un solo uso y se guardan como SHA-256 (son
aleatorios de 50 bits: no hace falta un hash lento). Tras MAX_FAILURES intentos fallidos se bloquea LOCK_MINUTES.
"""
import hashlib
import hmac
import io
import secrets
from datetime import datetime, timedelta, timezone

import pyotp
import segno
from fastapi import HTTPException, status

from app import ai
from app.models import User

ISSUER = "Salón Studio"
VALID_WINDOW = 1  # ±30 s de reloj desfasado
BACKUP_CODES = 10
MAX_FAILURES = 5
LOCK_MINUTES = 15
_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # sin 0/o/1/l/i para dictarlos sin errores


def _hash(code: str) -> str:
    return hashlib.sha256(code.replace("-", "").strip().lower().encode()).hexdigest()


def _secret(enc: str | None) -> str:
    return ai.decrypt(enc).get("secret", "")


def start_setup(user: User) -> dict:
    """Genera un secreto nuevo, PENDIENTE hasta confirmarlo con un código: el activo sigue valiendo mientras tanto."""
    secret = pyotp.random_base32()
    user.totp_pending_enc = ai.encrypt({"secret": secret})
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name=ISSUER)
    buf = io.BytesIO()
    segno.make(uri, error="m").save(buf, kind="svg", scale=5, border=2, xmldecl=False)
    return {"secret": secret, "otpauth_uri": uri, "qr_svg": buf.getvalue().decode()}


def activate_pending(user: User) -> list[str]:
    """El secreto pendiente pasa a activo y los códigos de respaldo anteriores se reemplazan."""
    user.totp_secret_enc, user.totp_pending_enc, user.totp_enabled = user.totp_pending_enc, None, True
    return new_backup_codes(user)


def new_backup_codes(user: User) -> list[str]:
    codes = ["".join(secrets.choice(_ALPHABET) for _ in range(10)) for _ in range(BACKUP_CODES)]
    user.totp_backup_hashes = [_hash(c) for c in codes]
    return [f"{c[:5]}-{c[5:]}" for c in codes]


def _check_lock(user: User, now: datetime) -> None:
    if user.totp_locked_until and user.totp_locked_until > now:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            {"code": "TOTP_LOCKED", "message": f"Demasiados intentos. Espera {LOCK_MINUTES} minutos e inténtalo de nuevo."})


def _matching_step(enc: str, last_step: int | None, code: str, now: datetime) -> int | None:
    """Paso de 30 s del código si coincide y es posterior al último aceptado (sin repetir códigos); si no, None."""
    totp = pyotp.TOTP(_secret(enc))
    step = int(now.timestamp()) // totp.interval
    for s in range(step - VALID_WINDOW, step + VALID_WINDOW + 1):
        if (last_step is None or s > last_step) and hmac.compare_digest(totp.at(s * totp.interval), code):
            return s
    return None


def _matches_backup(user: User, code: str) -> bool:
    h = _hash(code)
    hit = next((x for x in user.totp_backup_hashes if hmac.compare_digest(x, h)), None)
    if hit is None:
        return False
    user.totp_backup_hashes = [x for x in user.totp_backup_hashes if x != hit]  # de un solo uso
    return True


def verify(user: User, code: str, pending: bool = False) -> None:
    """Acepta un código TOTP (6 dígitos) del secreto activo, o del pendiente con pending=True; con el activo también uno
    de respaldo. Lanza 401/429. El llamador carga la fila con FOR UPDATE (sin carreras) y hace commit."""
    now = datetime.now(timezone.utc)
    _check_lock(user, now)
    code = code.strip().replace(" ", "")
    enc = user.totp_pending_enc if pending else user.totp_secret_enc
    last_step = None if pending else user.totp_last_step  # el último paso aceptado es del secreto activo, no del nuevo
    step = _matching_step(enc, last_step, code, now) if enc and code.isdigit() and len(code) == 6 else None
    if step is not None:
        user.totp_last_step = step
    ok = step is not None or (not pending and bool(enc) and not code.isdigit() and _matches_backup(user, code))
    if ok:
        user.totp_failures, user.totp_locked_until = 0, None
        return
    user.totp_failures = (user.totp_failures or 0) + 1
    if user.totp_failures >= MAX_FAILURES:
        user.totp_failures, user.totp_locked_until = 0, now + timedelta(minutes=LOCK_MINUTES)
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, {"code": "TOTP_INVALID", "message": "El código no es válido"})
