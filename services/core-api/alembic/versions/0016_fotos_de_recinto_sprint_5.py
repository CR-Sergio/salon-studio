"""fotos de recinto: JARDIN (P-28), columnas extra (P-27), archivado (Plan Fase 2 · Sprint 5)

Revision ID: 0016
Revises: 0015
Create Date: 2026-11-05 18:30:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0016'
down_revision = '0015'
branch_labels = None
depends_on = None

photo_status = postgresql.ENUM('PROCESSING', 'READY', 'FAILED', name='photo_status')


def upgrade() -> None:
    with op.get_context().autocommit_block():  # ADD VALUE no corre dentro de una transacción
        op.execute("ALTER TYPE area_type ADD VALUE IF NOT EXISTS 'JARDIN'")
    photo_status.create(op.get_bind(), checkfirst=True)
    op.add_column('location_photos', sa.Column('tenant_id', sa.UUID(), nullable=True))
    op.execute("UPDATE location_photos p SET tenant_id = l.tenant_id FROM locations l WHERE l.id = p.location_id")
    op.alter_column('location_photos', 'tenant_id', nullable=False)
    op.create_foreign_key('location_photos_tenant_id_fkey', 'location_photos', 'tenants', ['tenant_id'], ['id'], ondelete='CASCADE')
    op.create_index('ix_location_photos_tenant_id', 'location_photos', ['tenant_id'])
    op.add_column('location_photos', sa.Column('segmentation_url', sa.Text(), nullable=True))
    op.add_column('location_photos', sa.Column('label', sa.String(length=120), nullable=True))
    op.add_column('location_photos', sa.Column('status', postgresql.ENUM(name='photo_status', create_type=False),
                                               nullable=False, server_default='READY'))
    op.alter_column('location_photos', 'status', server_default=None)
    op.add_column('location_photos', sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('location_photos', sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False))


def downgrade() -> None:
    for col in ('created_at', 'archived_at', 'status', 'label', 'segmentation_url'):
        op.drop_column('location_photos', col)
    op.drop_index('ix_location_photos_tenant_id', table_name='location_photos')
    op.drop_constraint('location_photos_tenant_id_fkey', 'location_photos', type_='foreignkey')
    op.drop_column('location_photos', 'tenant_id')
    photo_status.drop(op.get_bind(), checkfirst=True)
    # 'JARDIN' se queda en area_type: PostgreSQL no permite quitar valores de un enum
