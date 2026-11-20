"""Sprint 10 (MrM 20/11/2026): quién escribió cada mensaje de WhatsApp. `sender` = CONTACT | BOT | AGENT y, si es AGENT,
`agent_user_id` (el vendedor). `kind` sigue siendo el tipo de mensaje. A03 pinta las tres burbujas distinto.
P-43 "Reenviar acceso": la invitación del anfitrión guarda su lead para encontrar al HOST y reemplazar su enlace.

Revision ID: 0023
Revises: 0022
Create Date: 2026-11-20 10:00:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0023'
down_revision = '0022'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('host_invites', sa.Column('lead_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('leads.id', ondelete='SET NULL'),
                                            nullable=True, index=True))
    op.add_column('wa_messages', sa.Column('sender', sa.String(7)), schema='whatsapp')
    op.add_column('wa_messages', sa.Column('agent_user_id', postgresql.UUID(as_uuid=True),
                                           sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True), schema='whatsapp')
    # Lo anterior: las entradas son del cliente y las salidas, del bot (el vendedor no podía escribir antes del Sprint 10)
    op.execute("UPDATE whatsapp.wa_messages SET sender = CASE WHEN direction = 'IN' THEN 'CONTACT' ELSE 'BOT' END")
    op.alter_column('wa_messages', 'sender', nullable=False, schema='whatsapp')
    op.create_check_constraint('ck_wa_messages_sender', 'wa_messages', "sender IN ('CONTACT', 'BOT', 'AGENT')", schema='whatsapp')
    # SET NULL al borrar el usuario no debe tumbar la fila: solo se exige el vendedor al escribirla
    op.create_check_constraint('ck_wa_messages_agent', 'wa_messages', "sender = 'AGENT' OR agent_user_id IS NULL", schema='whatsapp')


def downgrade() -> None:
    op.drop_constraint('ck_wa_messages_agent', 'wa_messages', schema='whatsapp')
    op.drop_constraint('ck_wa_messages_sender', 'wa_messages', schema='whatsapp')
    op.drop_column('wa_messages', 'agent_user_id', schema='whatsapp')
    op.drop_column('wa_messages', 'sender', schema='whatsapp')
    op.drop_column('host_invites', 'lead_id')
