"""La marca y los nombres de la empresa después de la venta, y qué pasa al apagar el módulo de invitados · DEC 23/12/2026."""
from io import BytesIO

import pytest
from PIL import Image
from sqlalchemy import select

from app import hosts
from app.models import EventType, Guest, HostInvite, Lead, RsvpStatus, Tenant, TenantSettings
from app.routers.guest_tools import event_phrase
from tests.test_sprint11 import LOPEZ, env, internal, send_all, setup_guests, tap  # noqa: F401 · env es un fixture


@pytest.fixture
def branded(env, db):  # noqa: F811
    db.add(TenantSettings(tenant_id=env["tid"], brand_name="Los Olivos", primary_color="#0A7D5A", dark_color="#1B0A33",
                          event_types={"BODA": {"label": "Boda de jardín", "active": True}}, stage_labels={}))
    db.commit()
    return env


def test_el_pase_que_se_manda_lleva_los_colores_de_la_empresa(client, branded, db, bucket):
    setup_guests(client, branded)
    inv = send_all(client, branded, db)[LOPEZ]
    first = tap(client, branded, LOPEZ, f"rsvp:si:{inv.id}").json()
    tap(client, branded, LOPEZ, next(b for m in first["messages"] for b in m.get("buttons", []))["id"])
    saved = next(v for k, v in bucket.items() if k.startswith(f"passes/{branded['tid']}/"))
    png = saved if isinstance(saved, bytes) else saved[0]
    assert Image.open(BytesIO(png)).convert("RGB").getpixel((2, 2)) == (0x1B, 0x0A, 0x33)


def test_los_avisos_llaman_al_evento_como_la_empresa(branded, db):
    branded["ev"].event_type = EventType.BODA
    db.commit()
    assert event_phrase(db, branded["ev"], "Camila y Andrés") == "el evento «Boda de jardín» de Camila y Andrés"


def test_el_acceso_del_anfitrion_lleva_el_nombre_comercial(client, branded, db):
    invite = db.scalar(select(HostInvite).where(HostInvite.tenant_id == branded["tid"]))
    token = hosts.new_invite(db, db.get(Lead, invite.lead_id), invite.user_id).rsplit("/", 1)[1]
    db.commit()
    data = client.get(f"/api/v1/public/host-invites/{token}").json()
    assert data["tenant"] == "Los Olivos" and data["brand"]["palette"]["dark"] == "#1B0A33"


def test_sin_el_modulo_de_invitados_el_mensaje_lo_atiende_el_bot_comercial_y_un_toque_no_cambia_nada(client, env, db):  # noqa: F811
    setup_guests(client, env)
    inv = send_all(client, env, db)[LOPEZ]
    sender = {"tenant_id": str(env["tid"]), "phone": LOPEZ}
    assert internal(client, "guests/context", **sender).json()["guest"] is not None
    tenant = db.get(Tenant, env["tid"])
    tenant.modules = [m for m in tenant.modules if m != "WHATSAPP_INVITADOS"]
    db.commit()
    assert internal(client, "guests/context", **sender).json() == {"guest": None}
    assert tap(client, env, LOPEZ, f"rsvp:si:{inv.id}").status_code == 404
    db.expire_all()
    assert db.get(Guest, inv.guest_id).rsvp_status == RsvpStatus.PENDING


def test_el_cierre_no_cobra_en_cero_lo_que_la_empresa_no_ha_dado_de_alta(client, env, db):  # noqa: F811
    from fastapi import HTTPException

    from app.models import CatalogCategory, ChargeUnit, DecorationCatalog, Event, User
    from app.routers.closure import ExtraLineIn, _extras

    item = DecorationCatalog(tenant_id=env["tid"], category=CatalogCategory.RENTA_RECINTO, item_name="Hora extra", sku="REN-9", charge_unit=ChargeUnit.POR_HORA,
                             unit_price=0, available_in_quoter=False)
    db.add(item)
    db.commit()
    user, line = db.scalar(select(User).where(User.tenant_id == env["tid"])), [ExtraLineIn(catalog_item_id=item.id, quantity=3)]
    with pytest.raises(HTTPException) as e:
        _extras(db, user, Event(), line)
    assert e.value.status_code == 422
    item.available_in_quoter = True  # una cortesía a propósito sí entra
    db.commit()
    assert _extras(db, user, Event(), line)[0].name == "Hora extra"
