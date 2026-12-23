"""Fase 4 (docs/FASE4_DISENO.md §3): geometría de las mesas, croquis del evento y entradas en la puerta.

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-23 18:00:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0031'
down_revision = '0030'
branch_labels = None
depends_on = None

U = postgresql.UUID(as_uuid=True)
GEOMETRY = ('shape', 'x_m', 'y_m', 'length_m', 'width_m', 'rotation_deg', 'seats')


def upgrade() -> None:
    shape = postgresql.ENUM('ROUND', 'RECTANGULAR', 'VIP', name='table_shape')
    shape.create(op.get_bind())
    op.add_column('event_tables', sa.Column('shape', postgresql.ENUM(name='table_shape', create_type=False), nullable=True))
    for name in ('x_m', 'y_m', 'length_m', 'width_m'):
        op.add_column('event_tables', sa.Column(name, sa.Numeric(6, 2), nullable=True))
    op.add_column('event_tables', sa.Column('rotation_deg', sa.SmallInteger(), nullable=True))
    op.add_column('event_tables', sa.Column('seats', sa.SmallInteger(), nullable=True))
    op.create_check_constraint('ck_event_tables_geometry', 'event_tables', f"num_nulls({', '.join(GEOMETRY)}) IN (0, {len(GEOMETRY)})")
    op.create_check_constraint('ck_event_tables_seats', 'event_tables', 'seats BETWEEN 1 AND 40')

    op.create_table(
        'event_layouts',
        sa.Column('event_id', U, sa.ForeignKey('events.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('version', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('elements', postgresql.JSONB(), nullable=False, server_default='[]'),
        sa.Column('last_save', postgresql.JSONB(none_as_null=True), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    method = postgresql.ENUM('QR', 'MANUAL', name='check_in_method')
    method.create(op.get_bind())
    op.create_table(
        'check_ins',
        sa.Column('id', U, primary_key=True),
        sa.Column('event_id', U, sa.ForeignKey('events.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('guest_id', U, sa.ForeignKey('guests.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('people', sa.SmallInteger(), nullable=False),
        sa.Column('method', postgresql.ENUM(name='check_in_method', create_type=False), nullable=False),
        sa.Column('gate', sa.String(60), nullable=False),
        sa.Column('device_id', U, nullable=False),
        sa.Column('user_id', U, sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('entered_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('recorded_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('people BETWEEN 1 AND 20', name='ck_check_ins_people'),
    )


def downgrade() -> None:
    op.drop_table('check_ins')
    op.execute('DROP TYPE check_in_method')
    op.drop_table('event_layouts')
    op.drop_constraint('ck_event_tables_seats', 'event_tables', type_='check')
    op.drop_constraint('ck_event_tables_geometry', 'event_tables', type_='check')
    for name in GEOMETRY:
        op.drop_column('event_tables', name)
    op.execute('DROP TYPE table_shape')
