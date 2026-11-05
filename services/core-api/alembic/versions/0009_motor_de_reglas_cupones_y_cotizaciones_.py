"""motor de reglas, cupones y cotizaciones (Sprint 3)

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-05 00:25:28.579859
"""
from alembic import op
import sqlalchemy as sa
import geoalchemy2
from sqlalchemy.dialects import postgresql

revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('coupons',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('tenant_id', sa.UUID(), nullable=False),
    sa.Column('code', sa.String(length=40), nullable=False),
    sa.Column('discount_percentage', sa.Numeric(precision=5, scale=2), nullable=False),
    sa.Column('valid_until', sa.Date(), nullable=True),
    sa.Column('max_uses', sa.Integer(), nullable=True),
    sa.Column('active', sa.Boolean(), server_default='true', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'code', name='uq_coupons_tenant_code')
    )
    op.create_index(op.f('ix_coupons_tenant_id'), 'coupons', ['tenant_id'], unique=False)
    op.create_table('quotation_items',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('quotation_id', sa.UUID(), nullable=False),
    sa.Column('catalog_item_id', sa.UUID(), nullable=False),
    sa.Column('item_name', sa.String(length=200), nullable=False),
    sa.Column('category', postgresql.ENUM(name='catalog_category', create_type=False), nullable=False),
    sa.Column('charge_unit', postgresql.ENUM(name='charge_unit', create_type=False), nullable=False),
    sa.Column('quantity', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('unit_price', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['catalog_item_id'], ['decoration_catalog.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['quotation_id'], ['quotations.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_quotation_items_catalog_item_id'), 'quotation_items', ['catalog_item_id'], unique=False)
    op.create_index(op.f('ix_quotation_items_quotation_id'), 'quotation_items', ['quotation_id'], unique=False)
    op.add_column('business_rules', sa.Column('second_payment_percentage', sa.Numeric(precision=5, scale=2), server_default='40', nullable=False))
    op.add_column('business_rules', sa.Column('second_payment_days_before', sa.Integer(), server_default='90', nullable=False))
    op.add_column('business_rules', sa.Column('final_payment_percentage', sa.Numeric(precision=5, scale=2), server_default='30', nullable=False))
    op.add_column('business_rules', sa.Column('final_payment_days_before', sa.Integer(), server_default='15', nullable=False))
    op.add_column('business_rules', sa.Column('tentative_hold_hours', sa.Integer(), server_default='48', nullable=False))
    op.add_column('business_rules', sa.Column('quote_validity_days', sa.Integer(), server_default='7', nullable=False))
    op.add_column('business_rules', sa.Column('guest_tolerance_percentage', sa.Numeric(precision=5, scale=2), server_default='5', nullable=False))
    op.add_column('business_rules', sa.Column('extra_guest_price', sa.Numeric(precision=12, scale=2), server_default='0', nullable=False))
    op.add_column('business_rules', sa.Column('volume_discount_tiers', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False))
    op.add_column('business_rules', sa.Column('volume_discount_categories', postgresql.JSONB(astext_type=sa.Text()), server_default='["BANQUETE"]', nullable=False))
    op.add_column('business_rules', sa.Column('holiday_surcharge_percentage', sa.Numeric(precision=5, scale=2), server_default='0', nullable=False))
    op.add_column('business_rules', sa.Column('holiday_dates', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False))
    op.add_column('business_rules', sa.Column('tax_percentage', sa.Numeric(precision=5, scale=2), server_default='16', nullable=False))
    op.add_column('business_rules', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False))
    op.create_unique_constraint('uq_business_rules_tenant', 'business_rules', ['tenant_id'])
    # QUOTATIONS está vacía hasta este sprint: NOT NULL no requiere relleno
    op.add_column('quotations', sa.Column('tenant_id', sa.UUID(), nullable=False))
    op.add_column('quotations', sa.Column('event_date', sa.Date(), nullable=True))
    op.add_column('quotations', sa.Column('guest_count', sa.Integer(), nullable=True))
    op.add_column('quotations', sa.Column('location_id', sa.UUID(), nullable=True))
    op.add_column('quotations', sa.Column('coupon_id', sa.UUID(), nullable=True))
    op.add_column('quotations', sa.Column('surcharge_amount', sa.Numeric(precision=12, scale=2), server_default='0', nullable=False))
    op.add_column('quotations', sa.Column('tax_amount', sa.Numeric(precision=12, scale=2), server_default='0', nullable=False))
    op.add_column('quotations', sa.Column('valid_until', sa.Date(), nullable=True))
    op.add_column('quotations', sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False))
    op.add_column('quotations', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False))
    op.create_index(op.f('ix_quotations_coupon_id'), 'quotations', ['coupon_id'], unique=False)
    op.create_index(op.f('ix_quotations_location_id'), 'quotations', ['location_id'], unique=False)
    op.create_index(op.f('ix_quotations_tenant_id'), 'quotations', ['tenant_id'], unique=False)
    op.create_unique_constraint('uq_quotations_tenant_number', 'quotations', ['tenant_id', 'quote_number'])
    op.create_foreign_key('fk_quotations_tenant_id', 'quotations', 'tenants', ['tenant_id'], ['id'], ondelete='CASCADE')
    op.create_foreign_key('fk_quotations_location_id', 'quotations', 'locations', ['location_id'], ['id'], ondelete='SET NULL')
    op.create_foreign_key('fk_quotations_coupon_id', 'quotations', 'coupons', ['coupon_id'], ['id'], ondelete='SET NULL')


def downgrade() -> None:
    op.drop_constraint('uq_quotations_tenant_number', 'quotations', type_='unique')
    op.drop_index(op.f('ix_quotations_tenant_id'), table_name='quotations')
    op.drop_index(op.f('ix_quotations_location_id'), table_name='quotations')
    op.drop_index(op.f('ix_quotations_coupon_id'), table_name='quotations')
    op.drop_column('quotations', 'updated_at')
    op.drop_column('quotations', 'created_at')
    op.drop_column('quotations', 'valid_until')
    op.drop_column('quotations', 'tax_amount')
    op.drop_column('quotations', 'surcharge_amount')
    op.drop_column('quotations', 'coupon_id')
    op.drop_column('quotations', 'location_id')
    op.drop_column('quotations', 'guest_count')
    op.drop_column('quotations', 'event_date')
    op.drop_column('quotations', 'tenant_id')
    op.drop_constraint('uq_business_rules_tenant', 'business_rules', type_='unique')
    op.drop_column('business_rules', 'updated_at')
    op.drop_column('business_rules', 'tax_percentage')
    op.drop_column('business_rules', 'holiday_dates')
    op.drop_column('business_rules', 'holiday_surcharge_percentage')
    op.drop_column('business_rules', 'volume_discount_categories')
    op.drop_column('business_rules', 'volume_discount_tiers')
    op.drop_column('business_rules', 'extra_guest_price')
    op.drop_column('business_rules', 'guest_tolerance_percentage')
    op.drop_column('business_rules', 'quote_validity_days')
    op.drop_column('business_rules', 'tentative_hold_hours')
    op.drop_column('business_rules', 'final_payment_days_before')
    op.drop_column('business_rules', 'final_payment_percentage')
    op.drop_column('business_rules', 'second_payment_days_before')
    op.drop_column('business_rules', 'second_payment_percentage')
    op.drop_index(op.f('ix_quotation_items_quotation_id'), table_name='quotation_items')
    op.drop_index(op.f('ix_quotation_items_catalog_item_id'), table_name='quotation_items')
    op.drop_table('quotation_items')
    op.drop_index(op.f('ix_coupons_tenant_id'), table_name='coupons')
    op.drop_table('coupons')
