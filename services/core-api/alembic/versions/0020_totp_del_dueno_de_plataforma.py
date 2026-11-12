"""usuarios: verificación en dos pasos (TOTP) del PLATFORM_OWNER · DEC 12/11/2026 (Paso 0)

Revision ID: 0020
Revises: 0019
Create Date: 2026-11-12 12:00:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0020'
down_revision = '0019'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('users', sa.Column('totp_secret_enc', sa.Text(), nullable=True))
    op.add_column('users', sa.Column('totp_enabled', sa.Boolean(), server_default='false', nullable=False))
    op.add_column('users', sa.Column('totp_backup_hashes', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False))
    op.add_column('users', sa.Column('totp_last_step', sa.BigInteger(), nullable=True))
    op.add_column('users', sa.Column('totp_failures', sa.Integer(), server_default='0', nullable=False))
    op.add_column('users', sa.Column('totp_locked_until', sa.DateTime(timezone=True), nullable=True))
    op.add_column('users', sa.Column('totp_pending_enc', sa.Text(), nullable=True))
    op.add_column('users', sa.Column('session_version', sa.Integer(), server_default='0', nullable=False))


def downgrade() -> None:
    for c in ('session_version', 'totp_pending_enc', 'totp_locked_until', 'totp_failures', 'totp_last_step', 'totp_backup_hashes', 'totp_enabled', 'totp_secret_enc'):
        op.drop_column('users', c)
