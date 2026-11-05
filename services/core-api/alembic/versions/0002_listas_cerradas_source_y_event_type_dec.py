"""listas cerradas source y event_type (DEC)

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-04 23:51:38.915890
"""
from alembic import op
import sqlalchemy as sa
import geoalchemy2


revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


EVENT_TYPES = ("BODA", "XV_ANOS", "CORPORATIVO", "ANIVERSARIO", "OTRO")
SOURCES = ("WHATSAPP", "WEB", "REDES_SOCIALES", "REFERIDO", "MANUAL")

# Texto libre del Sprint 1 → valor de la lista cerrada; lo que no se reconoce cae en OTRO / MANUAL
EVENT_TYPE_CASE = """CASE
  WHEN {c} IS NULL OR btrim({c}) = '' THEN NULL
  WHEN unaccent_lower({c}) LIKE 'boda%' THEN 'BODA'
  WHEN unaccent_lower({c}) LIKE 'xv%' OR unaccent_lower({c}) LIKE '%quince%' THEN 'XV_ANOS'
  WHEN unaccent_lower({c}) LIKE 'corporativ%' THEN 'CORPORATIVO'
  WHEN unaccent_lower({c}) LIKE 'aniversario%' THEN 'ANIVERSARIO'
  ELSE 'OTRO' END::event_type"""
SOURCE_CASE = """CASE
  WHEN {c} IS NULL OR btrim({c}) = '' THEN NULL
  WHEN unaccent_lower({c}) LIKE 'whatsapp%' THEN 'WHATSAPP'
  WHEN unaccent_lower({c}) LIKE 'web%' OR unaccent_lower({c}) LIKE '%portal%' THEN 'WEB'
  WHEN unaccent_lower({c}) LIKE 'redes%' OR unaccent_lower({c}) LIKE '%instagram%' OR unaccent_lower({c}) LIKE '%facebook%' OR unaccent_lower({c}) LIKE '%tiktok%' THEN 'REDES_SOCIALES'
  WHEN unaccent_lower({c}) LIKE 'referid%' THEN 'REFERIDO'
  ELSE 'MANUAL' END::lead_source"""


def upgrade() -> None:
    # minúsculas sin acentos, sin depender de la extensión unaccent
    op.execute("""CREATE FUNCTION unaccent_lower(t text) RETURNS text IMMUTABLE LANGUAGE sql
                  AS $$ SELECT translate(lower(t), 'áéíóúñü', 'aeiounu') $$""")
    op.execute(f"CREATE TYPE event_type AS ENUM {EVENT_TYPES}")
    op.execute(f"CREATE TYPE lead_source AS ENUM {SOURCES}")
    op.execute("ALTER TABLE leads ALTER COLUMN event_type TYPE event_type USING " + EVENT_TYPE_CASE.format(c="event_type"))
    op.execute("ALTER TABLE leads ALTER COLUMN source TYPE lead_source USING " + SOURCE_CASE.format(c="source"))
    op.execute("ALTER TABLE events ALTER COLUMN event_type TYPE event_type USING " + EVENT_TYPE_CASE.format(c="event_type"))
    op.execute("DROP FUNCTION unaccent_lower(text)")


def downgrade() -> None:
    op.execute("ALTER TABLE events ALTER COLUMN event_type TYPE varchar(100)")
    op.execute("ALTER TABLE leads ALTER COLUMN source TYPE varchar(100)")
    op.execute("ALTER TABLE leads ALTER COLUMN event_type TYPE varchar(100)")
    op.execute("DROP TYPE lead_source")
    op.execute("DROP TYPE event_type")
