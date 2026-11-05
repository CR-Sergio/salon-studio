"""ai_jobs.payload: lo que se pidió al encolar (revisión de seguridad de P-22)

Revision ID: 0015
Revises: 0014
Create Date: 2026-11-05 18:00:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0015'
down_revision = '0014'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('ai_jobs', sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=True))


def downgrade() -> None:
    op.drop_column('ai_jobs', 'payload')
