"""P-38 · clientes sin teléfono alrededor de un evento: aviso y encuesta del anfitrión (P-42, C05), RSVP y borrado (P-45)."""
import uuid
from datetime import timedelta

import httpx
import pytest
from alembic import command
from sqlalchemy import select, text

from app.db import engine
from app.models import Event, Guest, Invitation, Lead, WaContact
from app.routers import events, whatsapp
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


def _lost_number(db, life, phone, **values):  # noqa: F811
    """Ese invitado perdió su número: sigue en su conversación."""
    contact = WaContact(tenant_id=life["tid"], channel_id=whatsapp.simulator_channel(db, life["tid"]).id, wa_user_id="MX.7", **values)
    db.add(contact)
    db.flush()
    guest = db.scalar(select(Guest).where(Guest.phone == phone))
    guest.phone, guest.wa_contact_id = None, contact.id
    db.commit()
    return guest, str(contact.id)


def test_la_conversacion_de_un_invitado_que_perdio_su_numero_se_borra_a_los_90_dias(client, life, db, freeze):  # noqa: F811
    setup_guests(client, life)
    guest, contact_id = _lost_number(db, life, MATEO)
    cancel(client, life)
    freeze(at(life["day"] + timedelta(days=90)))
    item = retention(client)[life["eid"]]
    assert item["contact_ids"] == [contact_id] and MATEO not in item["phones"]
    assert internal(client, f"retention/{life['eid']}/done").json() == {"purged": True}
    db.refresh(guest)
    assert (guest.phone, guest.wa_contact_id) == (None, None)


@pytest.mark.parametrize("why", ["es lead", "es invitado de otro evento"])
def test_la_conversacion_que_sigue_en_uso_no_se_borra(client, life, db, freeze, why):  # noqa: F811
    setup_guests(client, life)
    guest, contact_id = _lost_number(db, life, MATEO, **({"lead_id": life["lead_id"]} if why == "es lead" else {}))
    if why != "es lead":
        event = db.get(Event, guest.event_id)
        other = Event(tenant_id=event.tenant_id, quotation_id=event.quotation_id, location_id=event.location_id, title="Otro",
                      event_date=life["day"] + timedelta(days=300))
        db.add(other)
        db.flush()
        db.add(Guest(event_id=other.id, first_name="Mateo", wa_contact_id=uuid.UUID(contact_id)))
        db.commit()
    cancel(client, life)
    freeze(at(life["day"] + timedelta(days=90)))
    assert retention(client)[life["eid"]]["contact_ids"] == []


def test_el_pase_de_quien_perdio_su_numero_va_a_su_conversacion(client, life, db, monkeypatch):  # noqa: F811
    setup_guests(client, life)
    guest, contact_id = _lost_number(db, life, MATEO)
    if db.scalar(select(Invitation).where(Invitation.guest_id == guest.id)) is None:
        db.add(Invitation(guest_id=guest.id))
        db.commit()
    jobs = []
    monkeypatch.setattr(events, "_signed_post", lambda path, payload, **k: jobs.append(payload) or httpx.Response(200, json={"ok": True}))
    event = db.get(Event, guest.event_id)
    assert events._send_pass(db, guest, event, [], None) is None
    assert jobs[0]["contact_id"] == contact_id and "phone" not in jobs[0]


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
