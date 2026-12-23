"""Invitado cuyo número de WhatsApp ya es de otra persona (DECISIONES 23/12/2026).

`guests.wa_contact_id` dice en qué conversación sigue mientras no muestra su número nuevo; su `phone` queda vacío.
`guests.created_at` distingue a quien se agregó cuando el número ya había cambiado de dueño.
`wa_contact_id` no es llave foránea: el broker junta conversaciones y borra la que sobra antes de avisar al core-api.
El downgrade deja a esos invitados sin teléfono, como los que nunca lo tuvieron.

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-23 09:00:00
"""
from alembic import op
import sqlalchemy as sa

revision = '0029'
down_revision = '0028'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('guests', sa.Column('wa_contact_id', sa.UUID()))
    op.add_column('guests', sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index('ix_guests_wa_contact_id', 'guests', ['wa_contact_id'], postgresql_where=sa.text('wa_contact_id IS NOT NULL'))


def downgrade() -> None:
    op.drop_index('ix_guests_wa_contact_id', 'guests')
    op.drop_column('guests', 'created_at')
    op.drop_column('guests', 'wa_contact_id')
