"""modulos contratables, PLATFORM_OWNER y consumo (DEC)

Revision ID: 0013
Revises: 0012
Create Date: 2026-11-05 14:07:34.093342
"""
from alembic import op
import sqlalchemy as sa
import geoalchemy2
from sqlalchemy.dialects import postgresql

revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE user_role ADD VALUE IF NOT EXISTS 'PLATFORM_OWNER'")
    op.execute("CREATE TYPE ai_provider AS ENUM ('LOCAL', 'CLOUD_RUNPOD')")
    op.create_table('usage_events',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('tenant_id', sa.UUID(), nullable=False),
    sa.Column('kind', sa.Enum('RENDER', 'WHATSAPP_MESSAGE', name='usage_kind'), nullable=False),
    sa.Column('quantity', sa.Integer(), server_default='1', nullable=False),
    sa.Column('ref_id', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_usage_events_tenant_id'), 'usage_events', ['tenant_id'], unique=False)
    op.create_index('ix_usage_tenant_kind_created', 'usage_events', ['tenant_id', 'kind', 'created_at'], unique=False)
    op.add_column('tenants', sa.Column('modules', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False))
    op.add_column('tenants', sa.Column('max_renders_month', sa.Integer(), nullable=True))
    op.add_column('tenants', sa.Column('max_users', sa.Integer(), nullable=True))
    op.add_column('tenants', sa.Column('max_locations', sa.Integer(), nullable=True))
    op.add_column('tenants', sa.Column('max_whatsapp_month', sa.Integer(), nullable=True))
    op.add_column('tenants', sa.Column('ai_provider_override', postgresql.ENUM(name='ai_provider', create_type=False), nullable=True))
    op.alter_column('users', 'tenant_id',
               existing_type=sa.UUID(),
               nullable=True)
    # COMMIT para poder usar el valor nuevo del enum en la restricción
    op.execute("COMMIT")
    op.create_check_constraint('ck_users_tenant_por_rol', 'users', "(role = 'PLATFORM_OWNER') = (tenant_id IS NULL)")
    # DEC 06/11/2026: los tenants que ya existen (demo) quedan con todos los módulos
    op.execute("""UPDATE tenants SET modules = '["AMBIENTACION_IA", "WHATSAPP_COMERCIAL", "WHATSAPP_INVITADOS", "CROQUIS_2D", "CHECKIN_QR"]'::jsonb""")


def downgrade() -> None:
    op.execute("DELETE FROM users WHERE tenant_id IS NULL")
    op.drop_constraint('ck_users_tenant_por_rol', 'users', type_='check')
    op.alter_column('users', 'tenant_id',
               existing_type=sa.UUID(),
               nullable=False)
    op.drop_column('tenants', 'ai_provider_override')
    op.drop_column('tenants', 'max_whatsapp_month')
    op.drop_column('tenants', 'max_locations')
    op.drop_column('tenants', 'max_users')
    op.drop_column('tenants', 'max_renders_month')
    op.drop_column('tenants', 'modules')
    op.drop_index('ix_usage_tenant_kind_created', table_name='usage_events')
    op.drop_index(op.f('ix_usage_events_tenant_id'), table_name='usage_events')
    op.drop_table('usage_events')
    op.execute('DROP TYPE usage_kind')
    op.execute('DROP TYPE ai_provider')
    # PostgreSQL no quita valores de un enum: PLATFORM_OWNER se queda en user_role
