"""Multi-tenant: salones, su configuración y sus usuarios (DEC "Tablas adicionales")."""
import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, Enum, ForeignKey, func, Integer, LargeBinary, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, fk, pk
from app.models.enums import AiProvider, UserRole


class Tenant(Base):
    __tablename__ = "tenants"
    id: Mapped[uuid.UUID] = pk()
    name: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # DEC 05/11/2026: las fechas de negocio se calculan en la zona del salón (app.clock.tenant_today)
    timezone: Mapped[str] = mapped_column(String(64), server_default="America/Mexico_City")
    # DEC 06/11/2026 · módulos contratados (CORE va implícito) y límites; NULL = sin límite
    modules: Mapped[list] = mapped_column(JSONB, server_default="[]")
    max_renders_month: Mapped[int | None] = mapped_column(Integer)
    max_users: Mapped[int | None] = mapped_column(Integer)
    max_locations: Mapped[int | None] = mapped_column(Integer)
    max_whatsapp_month: Mapped[int | None] = mapped_column(Integer)
    ai_provider_override: Mapped[AiProvider | None] = mapped_column(Enum(AiProvider, name="ai_provider"))
    # P-41 (Sprint 11): llave Ed25519 del pase QR; la privada cifrada con Fernet, la pública en base64url (32 bytes)
    pass_private_key_enc: Mapped[str | None] = mapped_column(Text)
    pass_public_key: Mapped[str | None] = mapped_column(Text)


class TenantSettings(Base):  # DEC 23/12/2026 "Personalización por empresa"; sin fila = identidad de Salón Studio
    __tablename__ = "tenant_settings"
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), primary_key=True)
    brand_name: Mapped[str | None] = mapped_column(String(60))
    tagline: Mapped[str | None] = mapped_column(String(60))
    primary_color: Mapped[str | None] = mapped_column(String(7))
    dark_color: Mapped[str | None] = mapped_column(String(7))
    logo_png: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    logo_version: Mapped[str | None] = mapped_column(String(16))  # hash del logo: la URL cambia con él
    contact_phone: Mapped[str | None] = mapped_column(String(40))
    contact_email: Mapped[str | None] = mapped_column(String(320))
    website: Mapped[str | None] = mapped_column(String(200))
    proposal_note: Mapped[str | None] = mapped_column(String(600))  # cierre de la cotización en PDF y B04
    event_types: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")  # código → {label?, active?}
    stage_labels: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")  # código → nombre; los códigos no cambian
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class TenantConfigChange(Base):  # DEC 23/12/2026: quién cambió qué sección de una empresa
    __tablename__ = "tenant_config_changes"
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    user_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    sections: Mapped[list] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class User(Base):
    __tablename__ = "users"
    # DEC 06/11/2026: el PLATFORM_OWNER no pertenece a ningún salón; todos los demás sí
    __table_args__ = (CheckConstraint("(role = 'PLATFORM_OWNER') = (tenant_id IS NULL)", name="ck_users_tenant_por_rol"),)
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=True, index=True)
    email: Mapped[str] = mapped_column(String(320), unique=True)  # DEC P-4: correo único global
    password_hash: Mapped[str] = mapped_column(String(200))
    full_name: Mapped[str] = mapped_column(String(200))
    role: Mapped[UserRole] = mapped_column(Enum(UserRole, name="user_role"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # DEC 12/11/2026 · verificación en dos pasos (TOTP) del PLATFORM_OWNER: secreto cifrado con Fernet, códigos de
    # respaldo como SHA-256 (de un solo uso), último paso aceptado (sin repetir códigos) y bloqueo tras intentos fallidos
    totp_secret_enc: Mapped[str | None] = mapped_column(Text)
    totp_enabled: Mapped[bool] = mapped_column(Boolean, server_default="false")
    totp_backup_hashes: Mapped[list] = mapped_column(JSONB, server_default="[]")
    totp_last_step: Mapped[int | None] = mapped_column(BigInteger)
    totp_failures: Mapped[int] = mapped_column(Integer, server_default="0")
    totp_locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    totp_pending_enc: Mapped[str | None] = mapped_column(Text)  # secreto nuevo hasta confirmarlo (no apaga el activo)
    # Sube al cerrar sesión o al cambiar la verificación: invalida los JWT emitidos antes (claim "sv")
    session_version: Mapped[int] = mapped_column(Integer, server_default="0")


class HostInvite(Base):  # P-43: enlace de un solo uso para que el anfitrión defina su contraseña
    __tablename__ = "host_invites"
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    user_id: Mapped[uuid.UUID] = fk("users.id")
    lead_id: Mapped[uuid.UUID | None] = fk("leads.id", nullable=True)  # "Reenviar acceso" encuentra al HOST por su lead
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)  # SHA-256: el token en claro solo viaja por WhatsApp
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
