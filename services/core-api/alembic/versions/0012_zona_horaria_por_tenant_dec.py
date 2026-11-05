"""zona horaria por tenant (DEC)

Revision ID: 0012
Revises: 0011
Create Date: 2026-11-05 13:15:54.621066
"""
from alembic import op
import sqlalchemy as sa
import geoalchemy2


revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('tenants', sa.Column('timezone', sa.String(length=64), server_default='America/Mexico_City', nullable=False))


def downgrade() -> None:
    op.drop_column('tenants', 'timezone')
