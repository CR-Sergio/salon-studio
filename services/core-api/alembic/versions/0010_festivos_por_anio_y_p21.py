"""festivos por año y P-21 (DEC 05/11/2026)

- holiday_dates (lista fija de dos años) → custom_holidays + excluded_legal_holidays;
  los festivos de ley se calculan por año en app.pricing. Las fechas guardadas que no
  son de ley se conservan como fechas propias de una sola vez.
- P-21: las reglas que seguían con el valor inicial ["BANQUETE"] pasan a ["BANQUETE", "BEBIDAS"].

Revision ID: 0010
Revises: 0009
"""
import json
from datetime import date

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from app.pricing import official_holidays

    op.add_column("business_rules", sa.Column("custom_holidays", postgresql.JSONB(), server_default="[]", nullable=False))
    op.add_column("business_rules", sa.Column("excluded_legal_holidays", postgresql.JSONB(), server_default="[]", nullable=False))
    conn = op.get_bind()
    for rule_id, dates in conn.execute(sa.text("SELECT id, holiday_dates FROM business_rules")).all():
        own = sorted({d for d in dates or [] if date.fromisoformat(d) not in official_holidays(date.fromisoformat(d).year)})
        conn.execute(sa.text("UPDATE business_rules SET custom_holidays = CAST(:v AS jsonb) WHERE id = :i"), {"v": json.dumps(own), "i": rule_id})
    op.drop_column("business_rules", "holiday_dates")
    op.execute("""UPDATE business_rules SET volume_discount_categories = '["BANQUETE", "BEBIDAS"]'::jsonb
                  WHERE volume_discount_categories = '["BANQUETE"]'::jsonb""")
    op.alter_column("business_rules", "volume_discount_categories", server_default='["BANQUETE", "BEBIDAS"]')


def downgrade() -> None:
    op.alter_column("business_rules", "volume_discount_categories", server_default='["BANQUETE"]')
    op.add_column("business_rules", sa.Column("holiday_dates", postgresql.JSONB(), server_default="[]", nullable=False))
    # las fechas de una sola vez regresan a la lista; las recurrentes y las exclusiones no tienen equivalente
    op.execute("""UPDATE business_rules SET holiday_dates = COALESCE(
                    (SELECT jsonb_agg(v) FROM jsonb_array_elements_text(custom_holidays) v WHERE length(v) = 10), '[]'::jsonb)""")
    op.drop_column("business_rules", "excluded_legal_holidays")
    op.drop_column("business_rules", "custom_holidays")
