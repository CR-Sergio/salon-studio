"""P-43 (aprobada 14/11/2026): al pasar a WON (anticipo registrado por el ejecutivo, P-16) se crea el usuario HOST del
anfitrión y se le manda por WhatsApp un enlace de un solo uso para definir su contraseña (y su correo, si el lead no lo
tenía). El token en claro solo viaja en el mensaje; en la base queda su SHA-256.
"""
import hashlib
import logging
import secrets
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.activity import log
from app.config import WEB_PUBLIC_URL
from app.models import HostInvite, Lead, User, UserRole
from app.security import hash_password

INVITE_DAYS = 7
log_ = logging.getLogger("salon.hosts")


def placeholder_email(lead: Lead) -> str:
    """Si el lead no dio correo, el anfitrión lo escribe al abrir su enlace; mientras, uno interno y único."""
    return f"anfitrion-{lead.id.hex}@pendiente.salon-studio.example"


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_host_access(db: Session, lead: Lead) -> str | None:
    """Crea el HOST y su invitación (sin commit). Devuelve la URL de acceso, o None si ya tenía usuario."""
    email = (lead.email or placeholder_email(lead)).lower()
    if db.scalar(select(User.id).where(User.email.in_([email, placeholder_email(lead)]))):
        return None
    user = User(tenant_id=lead.tenant_id, email=email, role=UserRole.HOST,
                full_name=" ".join(filter(None, [lead.first_name, lead.last_name]))[:200],
                password_hash=hash_password(secrets.token_urlsafe(32)))  # inusable hasta que la defina con el enlace
    db.add(user)
    db.flush()
    token = secrets.token_urlsafe(32)
    db.add(HostInvite(tenant_id=lead.tenant_id, user_id=user.id, token_hash=token_hash(token),
                      expires_at=clock.now_utc() + timedelta(days=INVITE_DAYS)))
    log(db, lead, None, "HOST", "Se creó el acceso del anfitrión a su panel (P-43)")
    return f"{WEB_PUBLIC_URL}/anfitrion/acceso/{token}"
