"""unidades POR_HORA y POR_MESA, archivado de insumos (DEC)

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-05 00:20:36.782179
"""
from alembic import op
import sqlalchemy as sa
import geoalchemy2


revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # DEC "Unidades de cobro: 6" (PostgreSQL 12+ permite ADD VALUE dentro de la transacción)
    op.execute("ALTER TYPE charge_unit ADD VALUE IF NOT EXISTS 'POR_HORA'")
    op.execute("ALTER TYPE charge_unit ADD VALUE IF NOT EXISTS 'POR_MESA'")
    op.add_column('decoration_catalog', sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True))
    op.drop_constraint(op.f('uq_catalog_tenant_sku'), 'decoration_catalog', type_='unique')
    op.create_index('uq_catalog_tenant_sku_active', 'decoration_catalog', ['tenant_id', 'sku'], unique=True, postgresql_where=sa.text('archived_at IS NULL'))


def downgrade() -> None:
    op.drop_index('uq_catalog_tenant_sku_active', table_name='decoration_catalog', postgresql_where=sa.text('archived_at IS NULL'))
    op.create_unique_constraint(op.f('uq_catalog_tenant_sku'), 'decoration_catalog', ['tenant_id', 'sku'], postgresql_nulls_not_distinct=False)
    op.drop_column('decoration_catalog', 'archived_at')
    # PostgreSQL no quita valores de un enum; POR_HORA y POR_MESA se quedan en el tipo
