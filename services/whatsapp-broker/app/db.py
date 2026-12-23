"""Tablas del esquema `whatsapp` (P-46) tal como las crea la migración 0021 del core-api (una sola cadena de
migraciones). Aquí solo las columnas que usa el broker, sin FKs a `public` (el broker no toca las tablas del SRS)."""
from pgvector.sqlalchemy import Vector
from sqlalchemy import (Boolean, CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, MetaData, String, Table, Text, UniqueConstraint, create_engine,
                        func, text)
from sqlalchemy.dialects.postgresql import JSONB, UUID

from app.config import DATABASE_URL

engine = create_engine(DATABASE_URL, pool_pre_ping=True, hide_parameters=True)  # teléfonos y mensajes fuera de los logs
md = MetaData(schema="whatsapp")
U = UUID(as_uuid=True)


def _created():
    return Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False)


channels = Table(
    "wa_channels", md, Column("id", U, primary_key=True), Column("tenant_id", U, nullable=False),
    Column("provider", String(20), nullable=False), Column("phone_number_id", String(64), nullable=False, unique=True),
    Column("waba_id", String(64)), Column("credentials_encrypted", Text), Column("enabled", Boolean, server_default="false"))
contacts = Table(
    "wa_contacts", md, Column("id", U, primary_key=True), Column("tenant_id", U, nullable=False), Column("channel_id", U, nullable=False),
    Column("phone", String(40)), Column("wa_user_id", String(150)), Column("name", String(200)), Column("last_inbound_at", DateTime(timezone=True)),
    Column("mode", String(10), server_default="BOT", nullable=False), Column("lead_id", U), Column("state", JSONB, server_default="{}", nullable=False),
    _created(),
    UniqueConstraint("channel_id", "phone", name="uq_wa_contacts_channel_phone"),
    UniqueConstraint("channel_id", "wa_user_id", name="uq_wa_contacts_channel_user"),
    CheckConstraint("phone IS NOT NULL OR wa_user_id IS NOT NULL", name="ck_wa_contacts_identity"))
messages = Table(
    "wa_messages", md, Column("id", U, primary_key=True), Column("tenant_id", U, nullable=False), Column("channel_id", U, nullable=False),
    Column("contact_id", U, ForeignKey("whatsapp.wa_contacts.id"), nullable=False), Column("direction", String(3), nullable=False), Column("provider_message_id", String(200)),
    Column("kind", String(20), nullable=False), Column("sender", String(7), nullable=False), Column("agent_user_id", U),
    Column("body", JSONB, nullable=False), Column("status", String(12), nullable=False),
    Column("attempts", Integer, server_default="0", nullable=False), Column("last_error", String(500)), _created(),
    Index("uq_wa_messages_provider_id", "channel_id", "provider_message_id", unique=True,
          postgresql_where=text("provider_message_id IS NOT NULL")))
templates = Table(
    "wa_templates", md, Column("id", U, primary_key=True), Column("tenant_id", U, nullable=False), Column("channel_id", U, nullable=False),
    Column("name", String(100), nullable=False), Column("language", String(10), server_default="es_MX", nullable=False),
    Column("category", String(20), nullable=False), Column("status", String(12), nullable=False),
    Column("components", JSONB, server_default="[]", nullable=False),
    UniqueConstraint("channel_id", "name", "language", name="uq_wa_templates_channel_name_lang"))
bot_turns = Table(
    "bot_turns", md, Column("id", U, primary_key=True), Column("tenant_id", U, nullable=False), Column("message_id", U, nullable=False),
    Column("model", String(100), nullable=False), Column("device", String(10), nullable=False),
    Column("retrieved", JSONB, server_default="[]", nullable=False), Column("answer", Text, nullable=False),
    Column("handoff", Boolean, server_default="false", nullable=False), Column("latency_ms", Integer, nullable=False), _created())
chunks = Table(
    "knowledge_chunks", md, Column("id", U, primary_key=True), Column("tenant_id", U, nullable=False),
    Column("source_type", String(20), nullable=False), Column("source_id", String(64), nullable=False),
    Column("content_hash", String(64), nullable=False), Column("text", Text, nullable=False),
    Column("embedding", Vector(1024), nullable=False), _created(),
    UniqueConstraint("tenant_id", "content_hash", name="uq_knowledge_chunks_tenant_hash"))
