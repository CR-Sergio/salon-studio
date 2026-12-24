"""Procesamiento de IA y consumo por tenant (DEC 06/11/2026, P-22)."""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, func, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, fk, pk
from app.models.enums import AiJobKind, AiJobStatus, AiProvider, UsageKind


class UsageEvent(Base):  # DEC 06/11/2026: registro de consumo por tenant (renders, mensajes de WhatsApp)
    __tablename__ = "usage_events"
    __table_args__ = (Index("ix_usage_tenant_kind_created", "tenant_id", "kind", "created_at"),)
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    kind: Mapped[UsageKind] = mapped_column(Enum(UsageKind, name="usage_kind"))
    quantity: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    ref_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AiSettings(Base):
    """Configuración global del procesamiento IA (una sola fila). En base de datos para cambiarla en caliente."""
    __tablename__ = "ai_settings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    active_provider: Mapped[AiProvider] = mapped_column(Enum(AiProvider, name="ai_provider", create_type=False), default=AiProvider.LOCAL)
    fallback_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # P-40 (Sprint 10): modelo de lenguaje del bot, elegido en "Procesamiento IA". NUBE = solo la interfaz (OpenAI compatible)
    llm_provider: Mapped[str] = mapped_column(String(10), server_default="LOCAL")  # LOCAL | CLOUD
    llm_cloud_url: Mapped[str | None] = mapped_column(String(300))
    llm_cloud_model: Mapped[str | None] = mapped_column(String(100))
    llm_credentials_encrypted: Mapped[str | None] = mapped_column(Text)  # Fernet: {"api_key"}
    llm_credentials_hint: Mapped[str | None] = mapped_column(String(100))
    llm_last_test_ok: Mapped[bool | None] = mapped_column(Boolean)
    llm_last_test_detail: Mapped[str | None] = mapped_column(String(300))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class AiProviderConfig(Base):
    """Credenciales (cifradas en reposo) y última prueba de conexión de cada proveedor."""
    __tablename__ = "ai_provider_configs"
    provider: Mapped[AiProvider] = mapped_column(Enum(AiProvider, name="ai_provider", create_type=False), primary_key=True)
    credentials_encrypted: Mapped[str | None] = mapped_column(Text)
    credentials_hint: Mapped[str | None] = mapped_column(String(100))  # enmascarado: lo único que sale por la API
    credentials_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    tested_version: Mapped[int | None] = mapped_column(Integer)  # versión de credenciales con la que pasó la prueba
    last_test_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_test_ok: Mapped[bool | None] = mapped_column(Boolean)
    last_test_detail: Mapped[dict | None] = mapped_column(JSONB)


class AiProviderChange(Base):
    """Historial de cambios del panel: quién, cuándo, de qué a qué (sin secretos)."""
    __tablename__ = "ai_provider_changes"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    scope: Mapped[str] = mapped_column(String(80))  # GLOBAL, FALLBACK, CREDENTIALS:<prov>, TENANT:<id>
    from_value: Mapped[str | None] = mapped_column(String(200))
    to_value: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class AiJob(Base):
    """Trabajo de IA con el proveedor que lo ejecutó y sus tiempos reales (DEC: métricas y meta < 4 s)."""
    __tablename__ = "ai_jobs"
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID | None] = fk("tenants.id", nullable=True)  # None: pruebas del panel
    kind: Mapped[AiJobKind] = mapped_column(Enum(AiJobKind, name="ai_job_kind"))
    status: Mapped[AiJobStatus] = mapped_column(Enum(AiJobStatus, name="ai_job_status"), default=AiJobStatus.QUEUED)
    provider: Mapped[AiProvider] = mapped_column(Enum(AiProvider, name="ai_provider", create_type=False))  # con el que empezó
    provider_used: Mapped[AiProvider | None] = mapped_column(Enum(AiProvider, name="ai_provider", create_type=False))  # tras un respaldo
    ref_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    payload: Mapped[dict | None] = mapped_column(JSONB)  # lo que se pidió; la fuente de verdad frente al callback
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    result: Mapped[dict | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
