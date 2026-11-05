"""pagos y cotizacion congelada (Sprint 4)

Revision ID: 0011
Revises: 0010
Create Date: 2026-11-05 08:09:44.783587
"""
from alembic import op
import sqlalchemy as sa
import geoalchemy2
from sqlalchemy.dialects import postgresql

revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('payments',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('tenant_id', sa.UUID(), nullable=False),
    sa.Column('quotation_id', sa.UUID(), nullable=False),
    sa.Column('kind', sa.Enum('DEPOSIT', 'SECOND', 'FINAL', name='payment_kind'), nullable=False),
    sa.Column('amount', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('paid_at', sa.Date(), nullable=False),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('registered_by', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['quotation_id'], ['quotations.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['registered_by'], ['users.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_payments_quotation_id'), 'payments', ['quotation_id'], unique=False)
    op.create_index(op.f('ix_payments_registered_by'), 'payments', ['registered_by'], unique=False)
    op.create_index(op.f('ix_payments_tenant_id'), 'payments', ['tenant_id'], unique=False)
    op.add_column('quotations', sa.Column('breakdown_json', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column('quotations', sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('quotations', sa.Column('accepted_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('quotations', 'accepted_at')
    op.drop_column('quotations', 'sent_at')
    op.drop_column('quotations', 'breakdown_json')
    op.drop_index(op.f('ix_payments_tenant_id'), table_name='payments')
    op.drop_index(op.f('ix_payments_registered_by'), table_name='payments')
    op.drop_index(op.f('ix_payments_quotation_id'), table_name='payments')
    op.drop_table('payments')
    op.execute('DROP TYPE payment_kind')
