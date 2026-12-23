"""Clientes de WhatsApp sin teléfono (P-38; DECISIONES 22/12/2026).

Desde 2026 Meta puede entregar un mensaje solo con el identificador del cliente (BSUID, `from_user_id`), sin su teléfono.
`wa_contacts` guarda ese identificador y su teléfono pasa a ser opcional, igual que el del lead que nace de esa conversación.
El downgrade deja el identificador (o "") donde el esquema 0027 pide un teléfono.

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-22 23:30:00
"""
from alembic import op
import sqlalchemy as sa

revision = '0028'
down_revision = '0027'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('wa_contacts', sa.Column('wa_user_id', sa.String(150)), schema='whatsapp')
    op.alter_column('wa_contacts', 'phone', existing_type=sa.String(40), nullable=True, schema='whatsapp')
    op.create_unique_constraint('uq_wa_contacts_channel_user', 'wa_contacts', ['channel_id', 'wa_user_id'], schema='whatsapp')
    op.create_check_constraint('ck_wa_contacts_identity', 'wa_contacts', 'phone IS NOT NULL OR wa_user_id IS NOT NULL', schema='whatsapp')
    op.alter_column('leads', 'phone', existing_type=sa.String(40), nullable=True)
    op.execute("UPDATE leads SET phone = NULL WHERE phone = ''")  # los que dejó un downgrade
    op.execute("UPDATE whatsapp.wa_contacts SET wa_user_id = phone, phone = NULL WHERE phone ~ '^[A-Z]{2}[.]'")


def downgrade() -> None:
    op.execute("UPDATE leads SET phone = '' WHERE phone IS NULL")
    op.alter_column('leads', 'phone', existing_type=sa.String(40), nullable=False)
    op.drop_constraint('ck_wa_contacts_identity', 'wa_contacts', schema='whatsapp', type_='check')
    op.drop_constraint('uq_wa_contacts_channel_user', 'wa_contacts', schema='whatsapp', type_='unique')
    op.execute("UPDATE whatsapp.wa_contacts SET phone = left(wa_user_id, 40) WHERE phone IS NULL")
    op.alter_column('wa_contacts', 'phone', existing_type=sa.String(40), nullable=False, schema='whatsapp')
    op.drop_column('wa_contacts', 'wa_user_id', schema='whatsapp')
