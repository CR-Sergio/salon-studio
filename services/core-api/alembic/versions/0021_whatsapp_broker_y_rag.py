"""Fase 3 · Sprint 9: esquema `whatsapp` (P-46) con canales, contactos, mensajes, plantillas, turnos del bot y
fragmentos del RAG con embeddings bge-m3 (P-40); apartados liberados a mano desde A04.

Revision ID: 0021
Revises: 0020
Create Date: 2026-11-14 10:00:00
"""
from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision = '0021'
down_revision = '0020'
branch_labels = None
depends_on = None

S = "whatsapp"
UUID = postgresql.UUID(as_uuid=True)


def _id():
    return sa.Column('id', UUID, primary_key=True)


def _fk(name, target, index=True):
    return sa.Column(name, UUID, sa.ForeignKey(target, ondelete='CASCADE'), nullable=False, index=index)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute(f"CREATE SCHEMA IF NOT EXISTS {S}")
    op.create_table(
        'wa_channels', _id(), _fk('tenant_id', 'tenants.id'),
        sa.Column('provider', sa.String(20), nullable=False),
        sa.Column('phone_number_id', sa.String(64), nullable=False),
        sa.Column('waba_id', sa.String(64)),
        sa.Column('credentials_encrypted', sa.Text()),
        sa.Column('credentials_hint', sa.String(100)),
        sa.Column('enabled', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('last_test_at', sa.DateTime(timezone=True)),
        sa.Column('last_test_ok', sa.Boolean()),
        sa.Column('last_test_detail', sa.String(300)),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('phone_number_id', name='uq_wa_channels_phone_number_id'), schema=S)
    op.create_table(
        'wa_contacts', _id(), _fk('tenant_id', 'tenants.id'), _fk('channel_id', f'{S}.wa_channels.id'),
        sa.Column('phone', sa.String(40), nullable=False),
        sa.Column('name', sa.String(200)),
        sa.Column('last_inbound_at', sa.DateTime(timezone=True)),
        sa.Column('mode', sa.String(10), server_default='BOT', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('channel_id', 'phone', name='uq_wa_contacts_channel_phone'), schema=S)
    op.create_table(
        'wa_messages', _id(), _fk('tenant_id', 'tenants.id'), _fk('channel_id', f'{S}.wa_channels.id'),
        _fk('contact_id', f'{S}.wa_contacts.id'),
        sa.Column('direction', sa.String(3), nullable=False),
        sa.Column('provider_message_id', sa.String(200)),
        sa.Column('kind', sa.String(20), nullable=False),
        sa.Column('body', postgresql.JSONB(), nullable=False),
        sa.Column('status', sa.String(12), nullable=False),
        sa.Column('attempts', sa.Integer(), server_default='0', nullable=False),
        sa.Column('last_error', sa.String(500)),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False), schema=S)
    op.create_index('ix_whatsapp_wa_messages_created_at', 'wa_messages', ['created_at'], schema=S)
    op.create_index('uq_wa_messages_provider_id', 'wa_messages', ['channel_id', 'provider_message_id'], unique=True,
                    schema=S, postgresql_where=sa.text('provider_message_id IS NOT NULL'))
    op.create_table(
        'wa_templates', _id(), _fk('tenant_id', 'tenants.id'), _fk('channel_id', f'{S}.wa_channels.id'),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('language', sa.String(10), server_default='es_MX', nullable=False),
        sa.Column('category', sa.String(20), nullable=False),
        sa.Column('status', sa.String(12), nullable=False),
        sa.Column('components', postgresql.JSONB(), server_default='[]', nullable=False),
        sa.UniqueConstraint('channel_id', 'name', 'language', name='uq_wa_templates_channel_name_lang'), schema=S)
    op.create_table(
        'bot_turns', _id(), _fk('tenant_id', 'tenants.id'), _fk('message_id', f'{S}.wa_messages.id'),
        sa.Column('model', sa.String(100), nullable=False),
        sa.Column('device', sa.String(10), nullable=False),
        sa.Column('retrieved', postgresql.JSONB(), server_default='[]', nullable=False),
        sa.Column('answer', sa.Text(), nullable=False),
        sa.Column('handoff', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('latency_ms', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False), schema=S)
    op.create_table(
        'knowledge_chunks', _id(), _fk('tenant_id', 'tenants.id'),
        sa.Column('source_type', sa.String(20), nullable=False),
        sa.Column('source_id', sa.String(64), nullable=False),
        sa.Column('content_hash', sa.String(64), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('embedding', Vector(1024), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('tenant_id', 'content_hash', name='uq_knowledge_chunks_tenant_hash'), schema=S)
    op.create_index('ix_knowledge_chunks_embedding', 'knowledge_chunks', ['embedding'], schema=S, postgresql_using='hnsw',
                    postgresql_ops={'embedding': 'vector_cosine_ops'})


def downgrade() -> None:
    op.execute(f"DROP SCHEMA IF EXISTS {S} CASCADE")
