"""catalogo P-8, citas y bitacora (Sprint 2)

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-04 23:56:33.617933
"""
from alembic import op
import sqlalchemy as sa
import geoalchemy2
from sqlalchemy.dialects import postgresql


revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('appointments',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('tenant_id', sa.UUID(), nullable=False),
    sa.Column('lead_id', sa.UUID(), nullable=False),
    sa.Column('location_id', sa.UUID(), nullable=True),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('scheduled_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('status', sa.Enum('SCHEDULED', 'CONFIRMED', 'DONE', 'CANCELLED', name='appointment_status'), server_default='SCHEDULED', nullable=False),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('created_by', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['lead_id'], ['leads.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['location_id'], ['locations.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_appointments_created_by'), 'appointments', ['created_by'], unique=False)
    op.create_index(op.f('ix_appointments_lead_id'), 'appointments', ['lead_id'], unique=False)
    op.create_index(op.f('ix_appointments_location_id'), 'appointments', ['location_id'], unique=False)
    op.create_index(op.f('ix_appointments_tenant_id'), 'appointments', ['tenant_id'], unique=False)
    op.create_table('lead_activities',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('lead_id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=True),
    sa.Column('kind', sa.String(length=30), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['lead_id'], ['leads.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_lead_activities_created_at'), 'lead_activities', ['created_at'], unique=False)
    op.create_index(op.f('ix_lead_activities_lead_id'), 'lead_activities', ['lead_id'], unique=False)
    op.create_index(op.f('ix_lead_activities_user_id'), 'lead_activities', ['user_id'], unique=False)
    # DECORATION_CATALOG está vacía en la Fase 1 (el catálogo se carga desde este sprint)
    op.execute("CREATE TYPE catalog_category AS ENUM ('MANTELERIA_TEXTILES', 'SILLERIA_MOBILIARIO', 'VAJILLA_CRISTALERIA', "
               "'DISENO_FLORAL', 'ILUMINACION', 'PISTA_ESCENARIO', 'ENTRADA_RECEPCION', 'EXTERIORES', 'RENTA_RECINTO', "
               "'BANQUETE', 'BEBIDAS', 'LOGISTICA_PERSONAL')")
    op.execute("CREATE TYPE charge_unit AS ENUM ('POR_EVENTO', 'POR_PERSONA', 'POR_PIEZA', 'POR_SERVICIO')")
    op.execute("ALTER TABLE decoration_catalog ALTER COLUMN category TYPE catalog_category USING category::catalog_category")
    op.add_column('decoration_catalog', sa.Column('sku', sa.String(length=50), nullable=False))
    op.add_column('decoration_catalog', sa.Column('charge_unit', postgresql.ENUM(name='charge_unit', create_type=False), nullable=False))
    op.add_column('decoration_catalog', sa.Column('available_in_quoter', sa.Boolean(), server_default='true', nullable=False))
    op.create_unique_constraint('uq_catalog_tenant_sku', 'decoration_catalog', ['tenant_id', 'sku'])


def downgrade() -> None:
    op.drop_constraint('uq_catalog_tenant_sku', 'decoration_catalog', type_='unique')
    op.execute("ALTER TABLE decoration_catalog ALTER COLUMN category TYPE varchar(100)")
    op.drop_column('decoration_catalog', 'available_in_quoter')
    op.drop_column('decoration_catalog', 'charge_unit')
    op.drop_column('decoration_catalog', 'sku')
    op.execute('DROP TYPE charge_unit')
    op.execute('DROP TYPE catalog_category')
    op.drop_index(op.f('ix_lead_activities_user_id'), table_name='lead_activities')
    op.drop_index(op.f('ix_lead_activities_lead_id'), table_name='lead_activities')
    op.drop_index(op.f('ix_lead_activities_created_at'), table_name='lead_activities')
    op.drop_table('lead_activities')
    op.drop_index(op.f('ix_appointments_tenant_id'), table_name='appointments')
    op.drop_index(op.f('ix_appointments_location_id'), table_name='appointments')
    op.drop_index(op.f('ix_appointments_lead_id'), table_name='appointments')
    op.drop_index(op.f('ix_appointments_created_by'), table_name='appointments')
    op.drop_table('appointments')
    op.execute('DROP TYPE appointment_status')
