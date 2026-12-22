"""P-38 · clientes sin teléfono alrededor de un evento: aviso y encuesta del anfitrión (P-42, C05), RSVP y borrado (P-45)."""
import uuid
from datetime import timedelta

from alembic import command
from sqlalchemy import select, text

from app.db import engine
from app.models import Guest, Invitation, Lead, WaContact
from app.routers import whatsapp
from tests.test_migrations import _cfg
from tests.test_sprint11 import env  # noqa: F401
from tests.test_sprint11b import MATEO, at, cancel, closed, due, freeze, internal, life, retention, setup_guests  # noqa: F401


def _host_without_phone(db, life):  # noqa: F811
    contact = WaContact(tenant_id=life["tid"], channel_id=whatsapp.simulator_channel(db, life["tid"]).id, wa_user_id="MX.1", lead_id=life["lead_id"])
    db.add(contact)
    db.get(Lead, life["lead_id"]).phone = None
    db.commit()
    return str(contact.id)


def test_el_anfitrion_sin_telefono_recibe_y_contesta_su_encuesta(client, closed, db):  # noqa: F811
    contact_id = _host_without_phone(db, closed)
    [host] = [i for i in due(client) if "contact_id" in i]
    assert host["contact_id"] == contact_id and "phone" not in host
    tap = {"tenant_id": str(closed["tid"]), "tap": f"enc:{host['survey_id']}:salon:5"}
    assert internal(client, "surveys/tap", **tap, contact_id=str(uuid.uuid4())).status_code == 404
    assert internal(client, "surveys/tap", **tap, phone=None).status_code == 404
    assert internal(client, "surveys/tap", **tap, contact_id=contact_id).status_code == 200


def test_el_aviso_de_cancelacion_va_al_contacto_del_anfitrion(client, life, db):  # noqa: F811
    contact_id = _host_without_phone(db, life)
    assert cancel(client, life).status_code == 200
    host = life["cancel_jobs"][-1]["host"]
    assert host["contact_id"] == contact_id and "phone" not in host


def test_un_toque_sin_telefono_no_vale_por_una_invitacion_sin_telefono(client, life, db):  # noqa: F811
    guest = Guest(event_id=uuid.UUID(life["eid"]), first_name="Sin teléfono")
    db.add(guest)
    db.flush()
    inv = Invitation(guest_id=guest.id)
    db.add(inv)
    db.commit()
    for who in ({}, {"phone": None}, {"contact_id": str(uuid.uuid4())}):
        assert internal(client, "guests/rsvp", tenant_id=str(life["tid"]), tap=f"rsvp:si:{inv.id}", **who).status_code == 404
        assert internal(client, "guests/context", tenant_id=str(life["tid"]), **who).json() == {"guest": None}


def test_un_lead_sin_telefono_no_detiene_el_borrado_de_los_90_dias(client, life, db, freeze):  # noqa: F811
    setup_guests(client, life)
    _host_without_phone(db, life)
    cancel(client, life)
    freeze(at(life["day"] + timedelta(days=90)))
    assert MATEO in retention(client)[life["eid"]]["phones"]


def test_0028_ida_y_vuelta_con_un_cliente_sin_telefono(client, life, db):  # noqa: F811
    _host_without_phone(db, life)
    db.close()
    cfg = _cfg()
    try:
        command.downgrade(cfg, "0027")
        with engine.connect() as conn:
            assert conn.execute(text("SELECT phone FROM whatsapp.wa_contacts")).scalars().all() == ["MX.1"]
    finally:
        command.upgrade(cfg, "head")
    with engine.connect() as conn:
        assert conn.execute(select(Lead.phone).where(Lead.id == life["lead_id"])).scalar() is None
        [contact] = conn.execute(text("SELECT phone, wa_user_id FROM whatsapp.wa_contacts")).all()
        assert tuple(contact) == (None, "MX.1")
