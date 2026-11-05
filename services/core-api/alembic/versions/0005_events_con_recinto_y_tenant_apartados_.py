"""events con recinto y tenant, apartados de 48 h (DEC)

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-04 23:55:20.859872
"""
from alembic import op
import sqlalchemy as sa
import geoalchemy2


revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('date_holds',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('tenant_id', sa.UUID(), nullable=False),
    sa.Column('location_id', sa.UUID(), nullable=False),
    sa.Column('lead_id', sa.UUID(), nullable=False),
    sa.Column('hold_date', sa.Date(), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('status', sa.Enum('ACTIVE', 'RELEASED', 'CONVERTED', 'EXPIRED', name='hold_status'), server_default='ACTIVE', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['lead_id'], ['leads.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['location_id'], ['locations.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_date_holds_lead_id'), 'date_holds', ['lead_id'], unique=False)
    op.create_index(op.f('ix_date_holds_location_id'), 'date_holds', ['location_id'], unique=False)
    op.create_index(op.f('ix_date_holds_tenant_id'), 'date_holds', ['tenant_id'], unique=False)
    op.create_index('uq_date_holds_active', 'date_holds', ['location_id', 'hold_date'], unique=True, postgresql_where=sa.text("status = 'ACTIVE'"))
    # EVENTS está vacía en la Fase 1 (los eventos nacen en el Sprint 4), así que NOT NULL no requiere relleno
    op.add_column('events', sa.Column('location_id', sa.UUID(), nullable=False))
    op.add_column('events', sa.Column('tenant_id', sa.UUID(), nullable=False))
    op.create_index(op.f('ix_events_location_id'), 'events', ['location_id'], unique=False)
    op.create_index(op.f('ix_events_tenant_id'), 'events', ['tenant_id'], unique=False)
    op.create_unique_constraint('uq_events_location_date', 'events', ['location_id', 'event_date'])
    op.create_foreign_key('fk_events_tenant_id', 'events', 'tenants', ['tenant_id'], ['id'], ondelete='CASCADE')
    op.create_foreign_key('fk_events_location_id', 'events', 'locations', ['location_id'], ['id'], ondelete='RESTRICT')


def downgrade() -> None:
    op.drop_constraint('uq_events_location_date', 'events', type_='unique')
    op.drop_index(op.f('ix_events_tenant_id'), table_name='events')
    op.drop_index(op.f('ix_events_location_id'), table_name='events')
    op.drop_column('events', 'tenant_id')
    op.drop_column('events', 'location_id')
    op.drop_index('uq_date_holds_active', table_name='date_holds', postgresql_where=sa.text("status = 'ACTIVE'"))
    op.drop_index(op.f('ix_date_holds_tenant_id'), table_name='date_holds')
    op.drop_index(op.f('ix_date_holds_location_id'), table_name='date_holds')
    op.drop_index(op.f('ix_date_holds_lead_id'), table_name='date_holds')
    op.drop_table('date_holds')
    op.execute('DROP TYPE hold_status')
