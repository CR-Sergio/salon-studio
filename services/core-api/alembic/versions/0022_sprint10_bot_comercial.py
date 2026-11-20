"""Fase 3 · Sprint 10: lead y estado del diálogo en wa_contacts, invitaciones del anfitrión (P-43) y modelo de
lenguaje elegible en "Procesamiento IA" (P-40).

Revision ID: 0022
Revises: 0021
Create Date: 2026-11-14 22:00:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0022'
down_revision = '0021'
branch_labels = None
depends_on = None
UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.add_column('wa_contacts', sa.Column('lead_id', UUID, sa.ForeignKey('leads.id', ondelete='SET NULL'), nullable=True), schema='whatsapp')
    op.create_index('ix_whatsapp_wa_contacts_lead_id', 'wa_contacts', ['lead_id'], schema='whatsapp')
    op.add_column('wa_contacts', sa.Column('state', postgresql.JSONB(), server_default='{}', nullable=False), schema='whatsapp')
    for name, col in (('llm_provider', sa.Column('llm_provider', sa.String(10), server_default='LOCAL', nullable=False)),
                      ('llm_cloud_url', sa.Column('llm_cloud_url', sa.String(300))),
                      ('llm_cloud_model', sa.Column('llm_cloud_model', sa.String(100))),
                      ('llm_credentials_encrypted', sa.Column('llm_credentials_encrypted', sa.Text())),
                      ('llm_credentials_hint', sa.Column('llm_credentials_hint', sa.String(100))),
                      ('llm_last_test_ok', sa.Column('llm_last_test_ok', sa.Boolean())),
                      ('llm_last_test_detail', sa.Column('llm_last_test_detail', sa.String(300)))):
        op.add_column('ai_settings', col)
    op.create_table(
        'host_invites', sa.Column('id', UUID, primary_key=True),
        sa.Column('tenant_id', UUID, sa.ForeignKey('tenants.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('user_id', UUID, sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('token_hash', sa.String(64), nullable=False, unique=True),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('used_at', sa.DateTime(timezone=True)),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))


def downgrade() -> None:
    op.drop_table('host_invites')
    for c in ('llm_last_test_detail', 'llm_last_test_ok', 'llm_credentials_hint', 'llm_credentials_encrypted', 'llm_cloud_model',
              'llm_cloud_url', 'llm_provider'):
        op.drop_column('ai_settings', c)
    op.drop_column('wa_contacts', 'state', schema='whatsapp')
    op.drop_index('ix_whatsapp_wa_contacts_lead_id', 'wa_contacts', schema='whatsapp')
    op.drop_column('wa_contacts', 'lead_id', schema='whatsapp')
