"""Migraciones con datos: los valores del Sprint 1 se convierten a las listas cerradas (DEC)."""
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.db import engine

ROOT = Path(__file__).resolve().parents[1]


def _cfg():
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    return cfg


def test_0002_convierte_texto_libre_a_listas_cerradas():
    cfg = _cfg()
    command.downgrade(cfg, "0001")
    try:
        with engine.begin() as conn:
            tid = conn.execute(text("INSERT INTO tenants (id, name) VALUES (gen_random_uuid(), 'T') RETURNING id")).scalar()
            rows = [("Boda", "WhatsApp"), ("XV Años", "Referido VIP"), ("Corporativo", "Portal Web Oficial"),
                    ("Aniversario", "Instagram Ads"), ("Graduación", "Llamada"), (None, None)]
            for et, src in rows:
                conn.execute(text("INSERT INTO leads (id, tenant_id, first_name, phone, event_type, source) "
                                  "VALUES (gen_random_uuid(), :t, :n, '+528100000000', :e, :s)"),
                             {"t": tid, "n": f"{et}-{src}", "e": et, "s": src})
        command.upgrade(cfg, "head")
        with engine.connect() as conn:
            got = dict(conn.execute(text("SELECT first_name, event_type::text || '/' || source::text FROM leads")).all())
        assert got["Boda-WhatsApp"] == "BODA/WHATSAPP"
        assert got["XV Años-Referido VIP"] == "XV_ANOS/REFERIDO"
        assert got["Corporativo-Portal Web Oficial"] == "CORPORATIVO/WEB"
        assert got["Aniversario-Instagram Ads"] == "ANIVERSARIO/REDES_SOCIALES"
        assert got["Graduación-Llamada"] == "OTRO/MANUAL"
        assert got["None-None"] is None
    finally:
        command.upgrade(cfg, "head")


def test_0010_festivos_fijos_a_fechas_propias_y_p21():
    """La lista fija de festivos se convierte: los de ley se calculan solos; lo demás queda como fecha propia."""
    cfg = _cfg()
    command.downgrade(cfg, "0009")
    try:
        with engine.begin() as conn:
            tid = conn.execute(text("INSERT INTO tenants (id, name) VALUES (gen_random_uuid(), 'T') RETURNING id")).scalar()
            conn.execute(text("""INSERT INTO business_rules (id, tenant_id, deposit_percentage, holiday_dates, volume_discount_categories)
                                 VALUES (gen_random_uuid(), :t, 30, '["2027-01-01", "2027-02-14", "2027-12-31"]', '["BANQUETE"]')"""), {"t": tid})
        command.upgrade(cfg, "head")
        with engine.connect() as conn:
            row = conn.execute(text("SELECT custom_holidays, excluded_legal_holidays, volume_discount_categories FROM business_rules")).one()
        assert row == (["2027-02-14"], [], ["BANQUETE", "BEBIDAS"])
    finally:
        command.upgrade(cfg, "head")
