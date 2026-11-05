"""telefono E.164 e indice (tenant, phone)

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-04 23:53:05.428459
"""
from alembic import op
import sqlalchemy as sa
import geoalchemy2


revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None




def upgrade() -> None:
    # Normaliza los teléfonos existentes; los que no son válidos se quedan como están para no perder el dato
    from app.phones import to_e164

    conn = op.get_bind()
    for lead_id, phone in conn.execute(sa.text("SELECT id, phone FROM leads")).all():
        try:
            normalized = to_e164(phone)
        except ValueError:
            print(f"[0003] lead {lead_id}: teléfono no válido, se conserva tal cual")
            continue
        if normalized != phone:
            conn.execute(sa.text("UPDATE leads SET phone = :p WHERE id = :i"), {"p": normalized, "i": lead_id})
    op.create_index("ix_leads_tenant_phone", "leads", ["tenant_id", "phone"])


def downgrade() -> None:
    op.drop_index("ix_leads_tenant_phone", table_name="leads")
