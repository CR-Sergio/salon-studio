"""SRS §4 · Esquema v5.0: las 10 tablas con exactamente sus claves y atributos."""
from sqlalchemy import inspect, text

from app.db import engine

# Tabla → (claves PK/FK, atributos principales) tal como aparecen en el SRS §4
SRS_V5 = {
    "location_photos": ({"id", "location_id"}, {"area_type", "raw_photo_url", "depth_map_url"}),
    "decoration_catalog": ({"id", "tenant_id"}, {"category", "item_name", "texture_sample_url", "unit_price"}),
    "ai_render_cache": ({"id", "quotation_id"}, {"selected_items_json", "rendered_image_url", "generation_time_ms"}),
    "leads": ({"id", "tenant_id"}, {"first_name", "phone", "stage", "budget"}),
    "quotations": ({"id", "lead_id"}, {"quote_number", "subtotal", "discount_amount", "total", "status"}),
    "events": ({"id", "quotation_id"}, {"title", "event_type", "event_date", "max_capacity"}),
    "locations": ({"id"}, {"name", "address", "geo_coordinates"}),
    "guests": ({"id", "event_id"}, {"first_name", "phone", "rsvp_status", "selected_menu", "table_id"}),
    "invitations": ({"id", "guest_id"}, {"qr_code_hash", "whatsapp_msg_id", "sent_at", "confirmed_at"}),
    "business_rules": ({"id", "tenant_id"}, {"deposit_percentage", "cancellation_policy_json"}),
}
SRS_FKS = {
    "location_photos": ("location_id", "locations"),
    "decoration_catalog": ("tenant_id", "tenants"),
    "ai_render_cache": ("quotation_id", "quotations"),
    "leads": ("tenant_id", "tenants"),
    "quotations": ("lead_id", "leads"),
    "events": ("quotation_id", "quotations"),
    "guests": ("event_id", "events"),
    "invitations": ("guest_id", "guests"),
    "business_rules": ("tenant_id", "tenants"),
}


def test_las_10_tablas_del_srs_tienen_sus_claves_y_atributos():
    insp = inspect(engine)
    for table, (keys, attrs) in SRS_V5.items():
        cols = {c["name"] for c in insp.get_columns(table)}
        assert keys | attrs <= cols, f"{table}: faltan {(keys | attrs) - cols}"
        assert insp.get_pk_constraint(table)["constrained_columns"] == ["id"]


def test_fks_del_srs():
    insp = inspect(engine)
    for table, (col, target) in SRS_FKS.items():
        fks = {(fk["constrained_columns"][0], fk["referred_table"]) for fk in insp.get_foreign_keys(table)}
        assert (col, target) in fks, f"{table}.{col} → {target}"


def _enum(name):
    with engine.connect() as conn:
        return conn.execute(text("SELECT enum_range(NULL::%s)::text[]" % name)).scalar()


def test_enums_del_srs():
    # MESAS, ENTRADA y PISTA del SRS + JARDIN aprobado (DEC P-28)
    assert _enum("area_type") == ["MESAS", "ENTRADA", "PISTA", "JARDIN"]
    # NEW, QUALIFIED y WON del SRS + etapas aprobadas en DECISIONES
    assert _enum("lead_stage") == ["NEW", "CONTACTED", "APPOINTMENT", "PROPOSAL_SENT", "QUALIFIED", "WON", "LOST"]


def test_geo_coordinates_es_postgis():
    with engine.connect() as conn:
        udt = conn.execute(text(
            "SELECT udt_name FROM information_schema.columns WHERE table_name='locations' AND column_name='geo_coordinates'"
        )).scalar()
    assert udt == "geography"


def test_tablas_multi_tenant():
    insp = inspect(engine)
    assert {"tenant_id", "email", "role"} <= {c["name"] for c in insp.get_columns("users")}
    assert "tenant_id" in {c["name"] for c in insp.get_columns("locations")}  # DEC P-2
    assert _enum("user_role") == ["ADMIN", "SALES", "HOST", "PLATFORM_OWNER", "WORKER"]  # DEC P-3 + DEC 06/11/2026 + MrM 24/12/2026
