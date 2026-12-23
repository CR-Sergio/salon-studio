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


def test_0025_rsvp_enum_mesas_del_evento_y_pase_sin_hash():
    """SPRINT11_DISENO §5.1: los NULL de rsvp_status pasan a PENDING, una mesa que no existe se suelta y el hash espera al pase."""
    cfg = _cfg()
    command.downgrade(cfg, "0024")
    try:
        with engine.begin() as conn:
            tid = conn.execute(text("INSERT INTO tenants (id, name) VALUES (gen_random_uuid(), 'T') RETURNING id")).scalar()
            loc = conn.execute(text("INSERT INTO locations (id, name, tenant_id) VALUES (gen_random_uuid(), 'L', :t) RETURNING id"), {"t": tid}).scalar()
            lead = conn.execute(text("INSERT INTO leads (id, tenant_id, first_name, phone) VALUES (gen_random_uuid(), :t, 'A', '+528100000000') RETURNING id"),
                                {"t": tid}).scalar()
            q = conn.execute(text("INSERT INTO quotations (id, lead_id, quote_number, tenant_id, subtotal, discount_amount, total, status) VALUES (gen_random_uuid(), :l, 'COT-1', :t, 0, 0, 0, 'ACCEPTED') RETURNING id"),
                             {"l": lead, "t": tid}).scalar()
            ev = conn.execute(text("INSERT INTO events (id, quotation_id, title, event_date, location_id, tenant_id) "
                                   "VALUES (gen_random_uuid(), :q, 'Boda', '2027-03-20', :l, :t) RETURNING id"), {"q": q, "l": loc, "t": tid}).scalar()
            for name, status in (("Nula", None), ("Conf", "CONFIRMED")):
                conn.execute(text("INSERT INTO guests (id, event_id, first_name, rsvp_status, table_id) VALUES (gen_random_uuid(), :e, :n, :s, gen_random_uuid())"),
                             {"e": ev, "n": name, "s": status})
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            got = dict(conn.execute(text("SELECT first_name, rsvp_status::text || '/' || party_size || '/' || menu_counts::text || '/' || "
                                         "coalesce(table_id::text, 'sin mesa') FROM guests")).all())
            assert got == {"Nula": "PENDING/1/{}/sin mesa", "Conf": "CONFIRMED/1/{}/sin mesa"}
            gid = conn.execute(text("SELECT id FROM guests WHERE first_name = 'Nula'")).scalar()
            conn.execute(text("INSERT INTO invitations (id, guest_id) VALUES (gen_random_uuid(), :g)"), {"g": gid})  # sin hash hasta el pase
            assert conn.execute(text("SELECT count(*) FROM invitations WHERE qr_code_hash IS NULL")).scalar() == 1
    finally:
        command.upgrade(cfg, "head")


def test_0027_estado_del_evento_y_vuelta_atras_con_cancelados():
    """SPRINT11B_DISENO §4.1: los eventos de antes quedan CONFIRMED y una fecha cancelada se puede reusar; el downgrade a 0026
    quita lo que ese esquema no puede guardar (el cancelado, su reembolso) y conserva el evento vigente."""
    cfg = _cfg()
    command.downgrade(cfg, "0026")
    try:
        with engine.begin() as conn:
            tid = conn.execute(text("INSERT INTO tenants (id, name) VALUES (gen_random_uuid(), 'T') RETURNING id")).scalar()
            loc = conn.execute(text("INSERT INTO locations (id, name, tenant_id) VALUES (gen_random_uuid(), 'L', :t) RETURNING id"), {"t": tid}).scalar()
            lead = conn.execute(text("INSERT INTO leads (id, tenant_id, first_name, phone) VALUES (gen_random_uuid(), :t, 'A', '+528100000000') RETURNING id"),
                                {"t": tid}).scalar()
            q = conn.execute(text("INSERT INTO quotations (id, lead_id, quote_number, tenant_id, subtotal, discount_amount, total, status) "
                                  "VALUES (gen_random_uuid(), :l, 'COT-1', :t, 0, 0, 0, 'ACCEPTED') RETURNING id"), {"l": lead, "t": tid}).scalar()
            args = {"q": q, "l": loc, "t": tid}
            insert = "INSERT INTO events (id, quotation_id, title, event_date, location_id, tenant_id) VALUES (gen_random_uuid(), :q, :n, '2027-03-20', :l, :t)"
            conn.execute(text(insert), {**args, "n": "Viejo"})
            conn.execute(text("INSERT INTO payments (id, tenant_id, quotation_id, kind, amount, paid_at) VALUES (gen_random_uuid(), :t, :q, 'DEPOSIT', 10, now())"), args)
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            assert conn.execute(text("SELECT status::text FROM events")).scalar() == "CONFIRMED"
            conn.execute(text("UPDATE events SET status = 'CANCELLED', cancelled_at = now()"))
            conn.execute(text(insert), {**args, "n": "Nuevo"})
            conn.execute(text("INSERT INTO payments (id, tenant_id, quotation_id, kind, amount, paid_at) VALUES (gen_random_uuid(), :t, :q, 'REFUND', 5, now())"), args)
        command.downgrade(cfg, "0026")
        with engine.connect() as conn:
            assert conn.execute(text("SELECT title FROM events")).scalars().all() == ["Nuevo"]
            assert conn.execute(text("SELECT kind::text FROM payments")).scalars().all() == ["DEPOSIT"]
    finally:
        command.upgrade(cfg, "head")


def test_los_modelos_y_las_migraciones_dicen_lo_mismo_de_events_y_survey_responses():
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    from app.models import Base
    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"include_object": lambda obj, name, kind, reflected, other: (
            name if kind == "table" else obj.table.name) in ("events", "survey_responses")})
        assert compare_metadata(ctx, Base.metadata) == []


def test_0031_baja_y_sube_sin_dejar_tipos_sueltos():
    cfg = _cfg()
    types = text("SELECT count(*) FROM pg_type WHERE typname IN ('table_shape', 'check_in_method')")
    command.downgrade(cfg, "0030")
    try:
        with engine.connect() as conn:
            assert conn.execute(types).scalar() == 0
    finally:
        command.upgrade(cfg, "head")
    with engine.connect() as conn:
        assert conn.execute(types).scalar() == 2
