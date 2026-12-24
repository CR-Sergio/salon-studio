"""Fase 3 · WhatsApp (P-38, P-39, P-40, P-46; aprobadas 14/11/2026).

Esquema propio `whatsapp`: lo escribe whatsapp-broker (conversación); el core-api configura canales y lee mensajes.
Valores cerrados como texto (no tipos ENUM de PostgreSQL) para que el broker los use sin compartir este módulo.
"""
import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, func, Index, Integer, String, Text, text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, fk, pk

WA = {"schema": "whatsapp"}
KNOWLEDGE_DIM = 1024  # bge-m3 (P-40)


class WaChannel(Base):  # P-39: un número de WhatsApp de un tenant (SIMULADOR o META_CLOUD)
    __tablename__ = "wa_channels"
    __table_args__ = (UniqueConstraint("phone_number_id", name="uq_wa_channels_phone_number_id"), WA)
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    provider: Mapped[str] = mapped_column(String(20))  # SIMULATOR | META_CLOUD
    phone_number_id: Mapped[str] = mapped_column(String(64))
    waba_id: Mapped[str | None] = mapped_column(String(64))
    credentials_encrypted: Mapped[str | None] = mapped_column(Text)  # Fernet: access_token, app_secret, verify_token
    credentials_hint: Mapped[str | None] = mapped_column(String(100))
    enabled: Mapped[bool] = mapped_column(Boolean, server_default="false")
    last_test_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_test_ok: Mapped[bool | None] = mapped_column(Boolean)
    last_test_detail: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class WaContact(Base):  # quien escribe por un canal; ventana de 24 h
    __tablename__ = "wa_contacts"
    __table_args__ = (UniqueConstraint("channel_id", "phone", name="uq_wa_contacts_channel_phone"),
                      UniqueConstraint("channel_id", "wa_user_id", name="uq_wa_contacts_channel_user"),
                      CheckConstraint("phone IS NOT NULL OR wa_user_id IS NOT NULL", name="ck_wa_contacts_identity"), WA)
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    channel_id: Mapped[uuid.UUID] = fk("whatsapp.wa_channels.id")
    phone: Mapped[str | None] = mapped_column(String(40))  # E.164
    wa_user_id: Mapped[str | None] = mapped_column(String(150))  # BSUID de Meta: quien tiene nombre de usuario puede llegar sin teléfono
    name: Mapped[str | None] = mapped_column(String(200))
    last_inbound_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    mode: Mapped[str] = mapped_column(String(10), server_default="BOT")  # BOT | HUMAN (guardarrail 5)
    lead_id: Mapped[uuid.UUID | None] = fk("leads.id", nullable=True)  # Sprint 10: el lead de esta conversación
    state: Mapped[dict] = mapped_column(JSONB, server_default="{}")  # estado del diálogo comercial (oferta pendiente, etc.)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class WaMessage(Base):  # entradas (idempotentes por message_id de Meta) y salidas
    __tablename__ = "wa_messages"
    __table_args__ = (
        Index("uq_wa_messages_provider_id", "channel_id", "provider_message_id", unique=True,
              postgresql_where=text("provider_message_id IS NOT NULL")),
        WA,
    )
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    channel_id: Mapped[uuid.UUID] = fk("whatsapp.wa_channels.id")
    contact_id: Mapped[uuid.UUID] = fk("whatsapp.wa_contacts.id")
    direction: Mapped[str] = mapped_column(String(3))  # IN | OUT
    provider_message_id: Mapped[str | None] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20))  # text | interactive | template | image | document
    sender: Mapped[str] = mapped_column(String(7))  # CONTACT | BOT | AGENT (quién lo escribió; MrM 20/11/2026)
    agent_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))  # solo si AGENT
    body: Mapped[dict] = mapped_column(JSONB)
    # IN: QUEUED → DONE | DEAD (cola de fallidos) · OUT: SENT → DELIVERED → READ | FAILED
    status: Mapped[str] = mapped_column(String(12))
    attempts: Mapped[int] = mapped_column(Integer, server_default="0")
    last_error: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class WaTemplate(Base):  # plantillas aprobadas (fuera de la ventana de 24 h)
    __tablename__ = "wa_templates"
    __table_args__ = (UniqueConstraint("channel_id", "name", "language", name="uq_wa_templates_channel_name_lang"), WA)
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    channel_id: Mapped[uuid.UUID] = fk("whatsapp.wa_channels.id")
    name: Mapped[str] = mapped_column(String(100))
    language: Mapped[str] = mapped_column(String(10), server_default="es_MX")
    category: Mapped[str] = mapped_column(String(20))  # UTILITY | MARKETING | AUTHENTICATION
    status: Mapped[str] = mapped_column(String(12))  # APPROVED | PENDING | REJECTED
    components: Mapped[list] = mapped_column(JSONB, server_default="[]")


class BotTurn(Base):  # guardarrail 4: cada respuesta del bot queda registrada
    __tablename__ = "bot_turns"
    __table_args__ = (WA,)
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    message_id: Mapped[uuid.UUID] = fk("whatsapp.wa_messages.id")
    model: Mapped[str] = mapped_column(String(100))
    device: Mapped[str] = mapped_column(String(10))  # GPU | CPU | CLOUD
    retrieved: Mapped[list] = mapped_column(JSONB, server_default="[]")
    answer: Mapped[str] = mapped_column(Text)
    handoff: Mapped[bool] = mapped_column(Boolean, server_default="false")
    latency_ms: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class KnowledgeChunk(Base):  # P-40 RAG: fragmentos del tenant con embedding bge-m3
    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        UniqueConstraint("tenant_id", "content_hash", name="uq_knowledge_chunks_tenant_hash"),
        Index("ix_knowledge_chunks_embedding", "embedding", postgresql_using="hnsw",
              postgresql_ops={"embedding": "vector_cosine_ops"}),
        WA,
    )
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    source_type: Mapped[str] = mapped_column(String(20))  # CATALOGO | REGLAS | RECINTO | EVENTO | FAQ
    source_id: Mapped[str] = mapped_column(String(64))
    content_hash: Mapped[str] = mapped_column(String(64))
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(Vector(KNOWLEDGE_DIM))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
