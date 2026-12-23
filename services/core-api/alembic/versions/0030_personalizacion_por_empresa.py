"""Personalización por empresa (DECISIONES 23/12/2026): marca, nombres del CRM, contacto e historial de cambios.

Sin fila en `tenant_settings` la empresa se ve como antes.

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-23 15:00:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0030'
down_revision = '0029'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'tenant_settings',
        sa.Column('tenant_id', sa.UUID(), sa.ForeignKey('tenants.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('brand_name', sa.String(60)),
        sa.Column('tagline', sa.String(60)),
        sa.Column('primary_color', sa.String(7)),
        sa.Column('dark_color', sa.String(7)),
        sa.Column('logo_png', sa.LargeBinary()),
        sa.Column('logo_version', sa.String(16)),
        sa.Column('contact_phone', sa.String(40)),
        sa.Column('contact_email', sa.String(320)),
        sa.Column('website', sa.String(200)),
        sa.Column('proposal_note', sa.String(600)),
        sa.Column('event_types', postgresql.JSONB(), server_default='{}', nullable=False),
        sa.Column('stage_labels', postgresql.JSONB(), server_default='{}', nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        'tenant_config_changes',
        sa.Column('id', sa.UUID(), primary_key=True),
        sa.Column('tenant_id', sa.UUID(), sa.ForeignKey('tenants.id', ondelete='CASCADE'), nullable=False),
        sa.Column('user_id', sa.UUID(), sa.ForeignKey('users.id', ondelete='SET NULL')),
        sa.Column('sections', postgresql.JSONB(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index('ix_tenant_config_changes_tenant_id', 'tenant_config_changes', ['tenant_id'])
    op.create_index('ix_tenant_config_changes_user_id', 'tenant_config_changes', ['user_id'])


def downgrade() -> None:
    op.drop_table('tenant_config_changes')
    op.drop_table('tenant_settings')
