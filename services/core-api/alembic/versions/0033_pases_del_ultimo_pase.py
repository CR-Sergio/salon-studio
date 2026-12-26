"""Cuántos pases dice el último pase enviado (#126).

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-25 00:00:00
"""
from alembic import op
import sqlalchemy as sa

revision = '0033'
down_revision = '0032'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # sin relleno: de los pases que ya salieron no se sabe cuántos decían, y NULL no se marca atrasado
    op.add_column('invitations', sa.Column('pass_party_size', sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column('invitations', 'pass_party_size')
