"""Respuestas de MrM del 24/12/2026 (docs/DECISIONES.md): usuario trabajador, anular entradas, mesa del último pase enviado y reglas de invitados.

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-24 02:00:00
"""
from alembic import op
import sqlalchemy as sa

revision = '0032'
down_revision = '0031'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE user_role ADD VALUE IF NOT EXISTS 'WORKER'")
    op.add_column('check_ins', sa.Column('voided_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('check_ins', sa.Column('voided_by', sa.UUID(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True))
    op.add_column('invitations', sa.Column('pass_table_number', sa.Integer(), nullable=True))
    # de los pases que ya salieron no se sabe qué mesa decían: se da por buena la de hoy, para no pedir reenvíos de más
    op.execute("""UPDATE invitations i SET pass_table_number = t.number FROM guests g JOIN event_tables t ON t.id = g.table_id
                  WHERE g.id = i.guest_id AND i.pass_sent_at IS NOT NULL""")
    op.add_column('business_rules', sa.Column('max_party_size', sa.SmallInteger(), server_default='20', nullable=False))
    op.add_column('business_rules', sa.Column('warn_over_capacity', sa.Boolean(), server_default='true', nullable=False))
    op.create_check_constraint('ck_business_rules_max_party_size', 'business_rules', 'max_party_size BETWEEN 1 AND 20')


def downgrade() -> None:
    op.drop_constraint('ck_business_rules_max_party_size', 'business_rules', type_='check')
    op.drop_column('business_rules', 'warn_over_capacity')
    op.drop_column('business_rules', 'max_party_size')
    op.drop_column('invitations', 'pass_table_number')
    # sin la columna, una entrada anulada volvería a contar
    op.execute('DELETE FROM check_ins WHERE voided_at IS NOT NULL')
    op.drop_column('check_ins', 'voided_by')
    op.drop_column('check_ins', 'voided_at')
    # PostgreSQL no quita valores de un enum: WORKER se queda en user_role, sin usuarios que lo usen
    op.execute("DELETE FROM users WHERE role::text = 'WORKER'")
