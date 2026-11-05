"""procesamiento IA: config, credenciales, historial y trabajos (P-22)

Revision ID: 0014
Revises: 0013
Create Date: 2026-11-05 14:13:53.338480
"""
from alembic import op
import sqlalchemy as sa
import geoalchemy2
from sqlalchemy.dialects import postgresql

revision = '0014'
down_revision = '0013'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('ai_provider_configs',
    sa.Column('provider', postgresql.ENUM(name='ai_provider', create_type=False), nullable=False),
    sa.Column('credentials_encrypted', sa.Text(), nullable=True),
    sa.Column('credentials_hint', sa.String(length=100), nullable=True),
    sa.Column('credentials_version', sa.Integer(), server_default='0', nullable=False),
    sa.Column('tested_version', sa.Integer(), nullable=True),
    sa.Column('last_test_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_test_ok', sa.Boolean(), nullable=True),
    sa.Column('last_test_detail', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.PrimaryKeyConstraint('provider')
    )
    op.create_table('ai_settings',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('active_provider', postgresql.ENUM(name='ai_provider', create_type=False), nullable=False),
    sa.Column('fallback_enabled', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.execute("INSERT INTO ai_settings (id, active_provider, fallback_enabled) VALUES (1, 'LOCAL', false)")
    op.execute("INSERT INTO ai_provider_configs (provider) VALUES ('LOCAL'), ('CLOUD_RUNPOD')")
    op.create_table('ai_jobs',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('tenant_id', sa.UUID(), nullable=True),
    sa.Column('kind', sa.Enum('PREPROCESS', 'RENDER_PREVIEW', 'RENDER_HIGH', 'TEST', 'BENCHMARK', name='ai_job_kind'), nullable=False),
    sa.Column('status', sa.Enum('QUEUED', 'RUNNING', 'DONE', 'FAILED', name='ai_job_status'), nullable=False),
    sa.Column('provider', postgresql.ENUM(name='ai_provider', create_type=False), nullable=False),
    sa.Column('provider_used', postgresql.ENUM(name='ai_provider', create_type=False), nullable=True),
    sa.Column('ref_id', sa.UUID(), nullable=True),
    sa.Column('duration_ms', sa.Integer(), nullable=True),
    sa.Column('result', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_ai_jobs_created_at'), 'ai_jobs', ['created_at'], unique=False)
    op.create_index(op.f('ix_ai_jobs_ref_id'), 'ai_jobs', ['ref_id'], unique=False)
    op.create_index(op.f('ix_ai_jobs_tenant_id'), 'ai_jobs', ['tenant_id'], unique=False)
    op.create_table('ai_provider_changes',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=True),
    sa.Column('scope', sa.String(length=80), nullable=False),
    sa.Column('from_value', sa.String(length=200), nullable=True),
    sa.Column('to_value', sa.String(length=200), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_ai_provider_changes_created_at'), 'ai_provider_changes', ['created_at'], unique=False)
    op.create_index(op.f('ix_ai_provider_changes_user_id'), 'ai_provider_changes', ['user_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_ai_provider_changes_user_id'), table_name='ai_provider_changes')
    op.drop_index(op.f('ix_ai_provider_changes_created_at'), table_name='ai_provider_changes')
    op.drop_table('ai_provider_changes')
    op.drop_index(op.f('ix_ai_jobs_tenant_id'), table_name='ai_jobs')
    op.drop_index(op.f('ix_ai_jobs_ref_id'), table_name='ai_jobs')
    op.drop_index(op.f('ix_ai_jobs_created_at'), table_name='ai_jobs')
    op.drop_table('ai_jobs')
    op.execute('DROP TYPE ai_job_kind')
    op.execute('DROP TYPE ai_job_status')
    op.drop_table('ai_settings')
    op.drop_table('ai_provider_configs')
