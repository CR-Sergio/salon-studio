"""Sprint 6: caché de renders (P-25/P-26), embeddings de texturas con pgvector (P-27) y trabajo EMBED_ITEM

Revision ID: 0018
Revises: 0017
Create Date: 2026-11-06 12:00:00
"""
from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision = '0018'
down_revision = '0017'
branch_labels = None
depends_on = None

render_level = postgresql.ENUM('PREVIEW', 'HIGH', name='render_level')
lighting_preset = postgresql.ENUM('WARM', 'AMBER', 'RGB_PARTY', 'NATURAL_DAY', name='lighting_preset')


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    with op.get_context().autocommit_block():  # ADD VALUE no corre dentro de una transacción
        op.execute("ALTER TYPE ai_job_kind ADD VALUE IF NOT EXISTS 'EMBED_ITEM'")
    render_level.create(op.get_bind(), checkfirst=True)
    lighting_preset.create(op.get_bind(), checkfirst=True)
    op.execute("DELETE FROM ai_render_cache")  # hasta hoy la tabla no se usaba (el render llega en este sprint)
    enum = lambda name: postgresql.ENUM(name=name, create_type=False)  # noqa: E731
    op.add_column('ai_render_cache', sa.Column('tenant_id', sa.UUID(), nullable=False))
    op.add_column('ai_render_cache', sa.Column('location_photo_id', sa.UUID(), nullable=True))
    op.add_column('ai_render_cache', sa.Column('cache_key', sa.String(length=64), nullable=False))
    op.add_column('ai_render_cache', sa.Column('level', enum('render_level'), nullable=False))
    op.add_column('ai_render_cache', sa.Column('lighting_preset', enum('lighting_preset'), nullable=False))
    op.add_column('ai_render_cache', sa.Column('status', enum('ai_job_status'), nullable=False))
    op.add_column('ai_render_cache', sa.Column('provider', enum('ai_provider'), nullable=True))
    op.add_column('ai_render_cache', sa.Column('warnings', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False))
    op.add_column('ai_render_cache', sa.Column('error', sa.Text(), nullable=True))
    op.add_column('ai_render_cache', sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False))
    op.add_column('ai_render_cache', sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True))
    op.alter_column('ai_render_cache', 'quotation_id', existing_type=sa.UUID(), nullable=True)  # P-26
    op.create_index('ix_ai_render_cache_created_at', 'ai_render_cache', ['created_at'])
    op.create_index('ix_ai_render_cache_location_photo_id', 'ai_render_cache', ['location_photo_id'])
    op.create_index('ix_ai_render_cache_tenant_id', 'ai_render_cache', ['tenant_id'])
    op.create_index('ix_render_cache_tenant_key', 'ai_render_cache', ['tenant_id', 'cache_key'])
    op.drop_constraint('ai_render_cache_quotation_id_fkey', 'ai_render_cache', type_='foreignkey')
    op.create_foreign_key('ai_render_cache_quotation_id_fkey', 'ai_render_cache', 'quotations', ['quotation_id'], ['id'], ondelete='SET NULL')
    op.create_foreign_key('ai_render_cache_location_photo_id_fkey', 'ai_render_cache', 'location_photos', ['location_photo_id'], ['id'], ondelete='SET NULL')
    op.create_foreign_key('ai_render_cache_tenant_id_fkey', 'ai_render_cache', 'tenants', ['tenant_id'], ['id'], ondelete='CASCADE')
    op.add_column('decoration_catalog', sa.Column('embedding', Vector(768), nullable=True))
    op.add_column('decoration_catalog', sa.Column('texture_patch_url', sa.Text(), nullable=True))
    op.add_column('decoration_catalog', sa.Column('texture_source_url', sa.Text(), nullable=True))


def downgrade() -> None:
    for col in ('texture_source_url', 'texture_patch_url', 'embedding'):
        op.drop_column('decoration_catalog', col)
    op.execute("DELETE FROM ai_render_cache")
    for name in ('ai_render_cache_tenant_id_fkey', 'ai_render_cache_location_photo_id_fkey', 'ai_render_cache_quotation_id_fkey'):
        op.drop_constraint(name, 'ai_render_cache', type_='foreignkey')
    op.create_foreign_key('ai_render_cache_quotation_id_fkey', 'ai_render_cache', 'quotations', ['quotation_id'], ['id'], ondelete='CASCADE')
    for name in ('ix_render_cache_tenant_key', 'ix_ai_render_cache_tenant_id', 'ix_ai_render_cache_location_photo_id', 'ix_ai_render_cache_created_at'):
        op.drop_index(name, table_name='ai_render_cache')
    op.alter_column('ai_render_cache', 'quotation_id', existing_type=sa.UUID(), nullable=False)
    for col in ('finished_at', 'created_at', 'error', 'warnings', 'provider', 'status', 'lighting_preset', 'level', 'cache_key',
                'location_photo_id', 'tenant_id'):
        op.drop_column('ai_render_cache', col)
    lighting_preset.drop(op.get_bind(), checkfirst=True)
    render_level.drop(op.get_bind(), checkfirst=True)
    # 'EMBED_ITEM' se queda en ai_job_kind y la extensión vector también (PostgreSQL no quita valores de un enum)
