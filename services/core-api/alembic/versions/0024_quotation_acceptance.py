"""Sprint 10b (MrM 20/11/2026, riesgo L2 aceptado): quién aceptó la propuesta. Sin usuario = en línea (B04, sin sesión);
se guardan la IP y el navegador de esa petición. A03 lo muestra en "Cotizaciones vinculadas".

Revision ID: 0024
Revises: 0023
Create Date: 2026-11-20 18:00:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0024'
down_revision = '0023'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('quotations', sa.Column('accepted_by_user_id', postgresql.UUID(as_uuid=True),
                                          sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True, index=True))
    op.add_column('quotations', sa.Column('accepted_ip', sa.String(64), nullable=True))
    op.add_column('quotations', sa.Column('accepted_user_agent', sa.String(300), nullable=True))


def downgrade() -> None:
    op.drop_column('quotations', 'accepted_user_agent')
    op.drop_column('quotations', 'accepted_ip')
    op.drop_column('quotations', 'accepted_by_user_id')
