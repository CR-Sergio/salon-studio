"""fotos: clases desactivadas a mano y versión de las máscaras (DEC 06/11/2026)

Revision ID: 0017
Revises: 0016
Create Date: 2026-11-06 10:00:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0017'
down_revision = '0016'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('location_photos', sa.Column('disabled_classes', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False))
    op.add_column('location_photos', sa.Column('masks_version', sa.Integer(), server_default='0', nullable=False))
    op.execute("UPDATE location_photos SET masks_version = 1 WHERE status = 'READY'")


def downgrade() -> None:
    op.drop_column('location_photos', 'masks_version')
    op.drop_column('location_photos', 'disabled_classes')
