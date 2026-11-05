"""recintos con aforos y medidas (DEC)

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-05 00:22:25.256599
"""
from alembic import op
import sqlalchemy as sa
import geoalchemy2


revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('locations', sa.Column('banquet_capacity', sa.Integer(), nullable=True))
    op.add_column('locations', sa.Column('cocktail_capacity', sa.Integer(), nullable=True))
    op.add_column('locations', sa.Column('area_m2', sa.Numeric(precision=10, scale=2), nullable=True))
    op.add_column('locations', sa.Column('length_m', sa.Numeric(precision=8, scale=2), nullable=True))
    op.add_column('locations', sa.Column('width_m', sa.Numeric(precision=8, scale=2), nullable=True))


def downgrade() -> None:
    op.drop_column('locations', 'width_m')
    op.drop_column('locations', 'length_m')
    op.drop_column('locations', 'area_m2')
    op.drop_column('locations', 'cocktail_capacity')
    op.drop_column('locations', 'banquet_capacity')
