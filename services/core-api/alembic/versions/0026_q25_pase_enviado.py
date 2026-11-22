"""Q25 (MrM 22/11/2026): confirmar a mano en B03 manda el pase por WhatsApp. `invitations.pass_sent_at` se escribe cuando
el core-api autoriza el envío del pase vigente (authorize-send, purpose PASS) y se borra con cada pase nuevo o al dejar de
estar confirmada; B01 muestra las filas confirmadas sin él ("sin pase enviado").

Revision ID: 0026
Revises: 0025
Create Date: 2026-11-22 10:00:00
"""
from alembic import op
import sqlalchemy as sa

revision = '0026'
down_revision = '0025'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('invitations', sa.Column('pass_sent_at', sa.DateTime(timezone=True), nullable=True))
    # los pases emitidos antes ya salieron por la conversación (toque de WhatsApp)
    op.execute("UPDATE invitations SET pass_sent_at = confirmed_at WHERE qr_code_hash IS NOT NULL")


def downgrade() -> None:
    op.drop_column('invitations', 'pass_sent_at')
