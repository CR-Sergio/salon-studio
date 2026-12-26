"""P-43 (aprobada 14/11/2026): al pasar a WON (anticipo registrado por el ejecutivo, P-16) se crea el usuario HOST del
anfitrión y se le manda por WhatsApp un enlace de un solo uso para definir su contraseña (y su correo, si el lead no lo
tenía). El token en claro solo viaja en el mensaje; en la base queda su SHA-256.
"""
import hashlib
import logging
import secrets
from datetime import timedelta

from sqlalchemy import delete, func, select, update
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


def account_to_confirm(db: Session, lead: Lead) -> User | None:
    """La cuenta de anfitrión que ya usa el correo del lead, si nada dice que sea suya: ningún lead con ella tiene su teléfono (#76).
    Quien ya activó la suya entra con esa aunque el correo de su ficha cambie."""
    account = db.scalar(select(User).where(User.email == (lead.email or "").lower(), User.role == UserRole.HOST, User.tenant_id == lead.tenant_id))
    host = host_of(db, lead)
    if account is None or host and host.session_version and owns_host_account(db, lead, host):
        return None
    known = select(Lead.id).join(HostInvite, HostInvite.lead_id == Lead.id).where(HostInvite.user_id == account.id)
    same = (Lead.id == lead.id) | (Lead.phone.is_not(None) & (Lead.phone == lead.phone))
    return None if db.scalar(known.where(same).limit(1)) else account


def _lock_accounts(db: Session, email: str, host: User | None) -> User | None:
    """Toma el correo, la cuenta del lead y la que ya usa ese correo. Devuelve esta última."""
    db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(email, 0))))  # dos leads a la vez con el mismo correo nuevo
    locked: dict = {}
    while True:
        existing = db.scalar(select(User).where(User.email == email))
        pending = {u.id: u for u in (host, existing) if u and u.id not in locked}
        if not pending:
            return existing
        for _, user in sorted(pending.items()):  # siempre en el mismo orden
            lock_host(db, user)
        locked |= pending  # mientras se esperaba, a la cuenta pudieron corregirle el correo: se busca otra vez


def _full_name(lead: Lead) -> str:
    return " ".join(filter(None, [lead.first_name, lead.last_name]))[:200]


def create_host_access(db: Session, lead: Lead, *, same_person_as: User | None = None) -> str | None:
    """Crea el HOST y su invitación (sin commit). Devuelve la URL de acceso, o None si no hay a quién avisar.
    Correo ya de un HOST del mismo salón (cliente que repite, DEC 21/12/2026): el lead se liga a esa cuenta si tiene el mismo teléfono
    o si el vendedor confirmó que es la misma persona (`same_person_as`, #76); si no, queda una nota y no se liga.
    Correo de un empleado o de otro salón: queda una nota en la bitácora del lead y se pide otro correo."""
    host = host_of(db, lead)
    email = (lead.email or placeholder_email(lead)).lower()
    existing = _lock_accounts(db, email, host)
    confirm = account_to_confirm(db, lead)
    own = bool(host) and owns_host_account(db, lead, host)
    # canceló y volvió a contratar (P-42): entra con la cuenta que ya activó, aunque su correo no esté en el lead. Un lead ligado
    # a la cuenta de otro (#22) la conserva solo mientras lleve ese correo
    if host and host.session_version and (own or (lead.email or host.email).lower() == host.email):
        log(db, lead, None, "HOST", "El anfitrión ya tiene su cuenta: el evento nuevo aparece en su panel")
        return f"{WEB_PUBLIC_URL}/anfitrion"
    if own and not host.session_version and existing in (None, host):  # nunca abrió su enlace, que quizá ya venció
        if host.email != email:
            _unlink_others(db, lead, host)
            host.email = email
        return new_invite(db, lead, host.id)
    shared = own and existing.role == UserRole.HOST and existing.tenant_id == lead.tenant_id and db.scalar(
        select(HostInvite.id).where(HostInvite.user_id == host.id, HostInvite.lead_id != lead.id).limit(1))
    if host and existing != host and (not own or shared):  # se le corrigió el correo: la cuenta anterior y sus eventos son de otra persona
        db.execute(delete(HostInvite).where(HostInvite.lead_id == lead.id, HostInvite.user_id == host.id))
    if existing is None:
        user = User(tenant_id=lead.tenant_id, email=email, role=UserRole.HOST,
                    full_name=_full_name(lead),
                    password_hash=hash_password(secrets.token_urlsafe(32)))  # inusable hasta que la defina con el enlace
        db.add(user)
        db.flush()
        log(db, lead, None, "HOST", "Se creó el acceso del anfitrión a su panel")
        return new_invite(db, lead, user.id)
    if existing.role == UserRole.HOST and existing.tenant_id == lead.tenant_id and not existing.session_version \
            and set(db.scalars(select(HostInvite.lead_id).where(HostInvite.user_id == existing.id))) == {lead.id}:
        return new_invite(db, lead, existing.id)  # la que se le creó antes de corregirle el correo dos veces: nadie más la usa
    if confirm and confirm != same_person_as:
        log(db, lead, None, "HOST", "El correo ya es de otro cliente con otro teléfono: no se ligó a su cuenta. Confirma en la ficha que es la "
                                    "misma persona, o corrige el correo")
        return None
    if confirm:
        now = clock.now_utc()  # los enlaces que se mandaron al otro teléfono dejan de servir
        db.execute(delete(HostInvite).where(HostInvite.lead_id == lead.id, HostInvite.user_id != confirm.id))  # ya no es dueño de la suya sin activar
        links = update(HostInvite).where(HostInvite.user_id == confirm.id)
        if not confirm.session_version:  # nadie la ha activado: su dueño es ahora este lead y los demás quedan como ligas
            db.execute(links.values(used_at=now, expires_at=now))
            return new_invite(db, lead, confirm.id)
    if existing.role == UserRole.HOST and existing.tenant_id == lead.tenant_id:
        log(db, lead, None, "HOST", "El correo ya es de un anfitrión del salón: se ligó este evento a su cuenta")
        # La liga es una invitación ya usada: un enlace con token iría al teléfono de ESTE lead y quien lo tenga tomaría la
        # cuenta; si aún no la activa, la invitación pendiente del primer lead sigue sirviendo.
        now = clock.now_utc()
        # el enlace sin usar que se mandó al correo anterior tampoco abre este evento
        db.execute(update(HostInvite).where(HostInvite.lead_id == lead.id, HostInvite.user_id != existing.id, HostInvite.used_at.is_(None))
                   .values(used_at=now))
        db.add(HostInvite(tenant_id=lead.tenant_id, user_id=existing.id, lead_id=lead.id,
                          token_hash=token_hash(secrets.token_urlsafe(32)), expires_at=now, used_at=now))
        return f"{WEB_PUBLIC_URL}/anfitrion"
    log(db, lead, None, "HOST", "El correo del lead ya pertenece a otro usuario: no se creó el acceso del anfitrión; "
                                "pide otro correo al cliente")
    return None


def resettable_account(db: Session, lead: Lead) -> User | None:
    """La cuenta que «Restablecer acceso» cierra desde esta ficha (#140): ya activada y de este cliente. Un evento ligado a ella (#22) solo
    cuenta si tiene el teléfono de su dueño (el primer evento quizá ya terminó); con otro teléfono sería la cuenta de otra persona (#49)."""
    host = host_of(db, lead)
    if host is None or not host.session_version:
        return None
    if owns_host_account(db, lead, host):
        return host
    owner_phone = db.scalar(select(Lead.phone).where(Lead.id == _owner_id(db, host)))
    return host if owner_phone and lead.phone == owner_phone else None


def reset_email(lead: Lead, account: User) -> str:
    """Con qué correo entrará el cliente: el de la ficha o, si no lo tiene, el que escribió al activar."""
    return (lead.email or account.email).lower()


def leads_sharing(db: Session, lead: Lead, account: User) -> list[Lead]:
    return list(db.scalars(select(Lead).where(Lead.id != lead.id, Lead.id.in_(
        select(HostInvite.lead_id).where(HostInvite.user_id == account.id))).order_by(Lead.created_at)))


def reset_host_access(db: Session, lead: Lead, account: User) -> str | None:
    """#140 (sin commit): cierra el acceso anterior y devuelve la URL del nuevo; None si falta confirmar que el correo corregido es suyo (#76).
    Si a la ficha le corrigieron el correo, la cuenta era de otra persona: la conserva quien tenga otro evento en ella.
    Lanza ValueError, sin cambiar nada, si el correo es de un empleado o de otro salón."""
    email = reset_email(lead, account)
    existing = _lock_accounts(db, email, account)
    if existing and (existing.role != UserRole.HOST or existing.tenant_id != lead.tenant_id):
        raise ValueError(email)
    if account.email != email and leads_sharing(db, lead, account):
        db.execute(delete(HostInvite).where(HostInvite.lead_id == lead.id, HostInvite.user_id == account.id))
        return create_host_access(db, lead)
    account.password_hash = hash_password(secrets.token_urlsafe(32))
    account.session_version += 1  # sus sesiones abiertas dejan de valer
    if existing in (None, account):
        if account.email != email:
            account.email, account.full_name = email, _full_name(lead)
        return new_invite(db, lead, account.id)
    account.email = f"cerrada-{account.id.hex}@pendiente.salon-studio.example"  # el correo queda libre para su dueño
    db.execute(delete(HostInvite).where(HostInvite.lead_id == lead.id, HostInvite.user_id == account.id))
    return create_host_access(db, lead)


def _unlink_others(db: Session, lead: Lead, host: User) -> None:
    """La cuenta cambia al correo corregido de su dueño: quien se ligó a ella por llevar el correo anterior es otra persona."""
    linked = HostInvite.user_id == host.id, HostInvite.lead_id != lead.id
    for other in db.scalars(select(Lead).where(Lead.id.in_(select(HostInvite.lead_id).where(*linked)))).all():
        log(db, other, None, "HOST", "La cuenta de anfitrión a la que estaba ligado cambió de correo: usa «Reenviar acceso» para darle la suya")
    db.execute(delete(HostInvite).where(*linked))


def lock_host(db: Session, host: User) -> None:
    """Quien emite un enlace y quien activa la cuenta toman primero al usuario: un enlace nunca sale después de la activación."""
    db.refresh(host, with_for_update={"key_share": True})


def new_invite(db: Session, lead: Lead, user_id) -> str:
    """Enlace nuevo de un solo uso (sin commit); los anteriores sin usar dejan de servir. Devuelve la URL."""
    now = clock.now_utc()
    for old in db.scalars(select(HostInvite).where(HostInvite.user_id == user_id, HostInvite.used_at.is_(None))):
        old.used_at = now  # invalidado: el GET/POST público solo acepta invitaciones sin used_at
    token = secrets.token_urlsafe(32)
    db.add(HostInvite(tenant_id=lead.tenant_id, user_id=user_id, lead_id=lead.id, token_hash=token_hash(token),
                      expires_at=now + timedelta(days=INVITE_DAYS)))
    return f"{WEB_PUBLIC_URL}/anfitrion/acceso/{token}"


def host_of(db: Session, lead: Lead) -> User | None:
    """El HOST del lead: por su invitación (aunque ya haya cambiado el correo) o por el correo provisional de ESTE lead.
    Nunca por lead.email: es texto libre y podría apuntar al anfitrión de otro lead (security-review 20/11/2026)."""
    uid = db.scalar(select(HostInvite.user_id).where(HostInvite.lead_id == lead.id).order_by(HostInvite.created_at.desc()).limit(1))
    if uid is None:
        uid = db.scalar(select(User.id).where(User.tenant_id == lead.tenant_id, User.role == UserRole.HOST,
                                              User.email == placeholder_email(lead)))
    return db.get(User, uid) if uid else None


def owns_host_account(db: Session, lead: Lead, host: User) -> bool:
    """La cuenta es del lead cuya invitación la creó; un lead ligado después (cliente que repite, #22) no lo es. La liga nace ya
    usada (`used_at` = `expires_at`) y va al final: `created_at` es el inicio de su transacción, que pudo abrirse antes que la del dueño."""
    return _owner_id(db, host) == lead.id or host.email == placeholder_email(lead)


def _owner_id(db: Session, host: User):
    link = HostInvite.used_at.is_not_distinct_from(HostInvite.expires_at)
    return db.scalar(select(HostInvite.lead_id).where(HostInvite.user_id == host.id).order_by(link, HostInvite.created_at).limit(1))
