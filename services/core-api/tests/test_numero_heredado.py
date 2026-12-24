"""P-38 · un número de WhatsApp que pasó a otra persona antes de que ella escriba · issue #80."""
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.models import Invitation, Lead, LeadActivity
from app.routers import whatsapp_portal
from tests.test_conversaciones_que_se_juntan import NEW_PHONE, _far_guest, _guest, _guests_api, _lost, _portal, _settle
from tests.test_cliente_sin_telefono import _contact, _find
from tests.test_sprint10 import PHONE, env  # noqa: F401


def test_el_lead_al_que_se_le_corrigio_el_numero_despues_del_cambio_lo_conserva(client, db, env):  # noqa: F811
    beto = _portal(client, env, "Beto", NEW_PHONE)
    since = datetime.now(timezone.utc)
    client.patch(f"/api/v1/crm/leads/{beto}", json={"phone": PHONE}, headers=env["h"])
    ana = _contact(db, env)
    _contact(db, env, "MX.2", phone=PHONE)
    _lost(client, env, ana, since)
    assert client.get(f"/api/v1/crm/leads/{beto}", headers=env["h"]).json()["phone"] == PHONE
    assert _find(client, env["tid"], phone=PHONE).json()["lead_id"] == beto


def test_el_numero_corregido_antes_del_cambio_si_se_pierde(client, db, env):  # noqa: F811
    ana_dos = _portal(client, env, "Ana otra vez", NEW_PHONE)
    client.patch(f"/api/v1/crm/leads/{ana_dos}", json={"phone": PHONE}, headers=env["h"])
    _lost(client, env, _contact(db, env))
    assert client.get(f"/api/v1/crm/leads/{ana_dos}", headers=env["h"]).json()["phone"] is None


def test_los_envios_dicen_desde_cuando_se_conoce_el_numero(client, db, env):  # noqa: F811
    lead = db.get(Lead, uuid.UUID(_portal(client, env, "Beto", NEW_PHONE)))
    assert whatsapp_portal.dial(db, lead) == {"phone": NEW_PHONE, "phone_since": lead.created_at.isoformat()}
    client.patch(f"/api/v1/crm/leads/{lead.id}", json={"phone": PHONE}, headers=env["h"])
    db.expire_all()
    changed = db.scalar(select(LeadActivity.created_at).where(LeadActivity.lead_id == lead.id).order_by(LeadActivity.created_at.desc()).limit(1))
    assert whatsapp_portal.dial(db, lead) == {"phone": PHONE, "phone_since": changed.isoformat()}
    ana = _contact(db, env, lead_id=lead.id, last_inbound_at=datetime.now(timezone.utc))
    assert whatsapp_portal.dial(db, lead) == {"contact_id": str(ana.id)}
    guest = _guest(db, env, client)
    assert guest.address == {"phone": PHONE, "phone_since": guest.created_at.isoformat()}


def test_si_la_conversacion_sigue_en_el_numero_anterior_no_se_le_pone_la_fecha_del_nuevo(client, db, env):  # noqa: F811
    """Con esa fecha el broker creería que el número que Ana dejó es de otra persona, y le mandaría ahí lo que es para Ana."""
    lead = db.get(Lead, uuid.UUID(_portal(client, env, "Ana", PHONE)))
    _contact(db, env, phone=PHONE, lead_id=lead.id, last_inbound_at=datetime.now(timezone.utc))
    client.patch(f"/api/v1/crm/leads/{lead.id}", json={"phone": NEW_PHONE}, headers=env["h"])
    db.expire_all()
    assert whatsapp_portal.dial(db, lead) == {"phone": PHONE}


def test_quien_toca_una_invitacion_registrada_con_otro_numero_recibe_respuesta(client, db, env, make_user):  # noqa: F811
    guest = _guest(db, env, client)
    mine = db.scalar(select(Invitation.id).where(Invitation.guest_id == guest.id))
    r = _guests_api(client, env, "rsvp", phone=NEW_PHONE, tap=f"rsvp:si:{mine}")
    assert r.status_code == 404 and r.json()["detail"] == {"code": "OTHER_NUMBER", "invitation_id": str(mine), "message": r.json()["detail"]["message"]}
    assert "otro número" in r.json()["detail"]["message"]
    db.refresh(guest)
    assert guest.rsvp_status.value == "PENDING"

    other, _ = make_user()  # la de otro salón no se distingue de una que no existe
    far = _far_guest(db, other.tenant_id)
    row = Invitation(guest_id=far.id)
    db.add(row)
    db.commit()
    alien = _guests_api(client, env, "rsvp", phone=NEW_PHONE, tap=f"rsvp:si:{row.id}")
    missing = _guests_api(client, env, "rsvp", phone=NEW_PHONE, tap=f"rsvp:si:{uuid.uuid4()}")
    assert alien.status_code == missing.status_code == 404 and alien.json() == missing.json()


def test_solo_cambian_los_leads_de_ese_salon(client, db, env, make_user):  # noqa: F811
    """Sin el salón en `_show_number`, un aviso movería el teléfono de un lead ajeno."""
    other, _ = make_user()
    far = Lead(tenant_id=other.tenant_id, first_name="Ajeno", phone=PHONE)
    db.add(far)
    db.commit()
    since = (datetime.now(timezone.utc) + timedelta(seconds=1)).isoformat()
    _settle(client, env, _contact(db, env, phone=NEW_PHONE), previous_phones={PHONE: since}, merged_leads=[str(far.id)])
    db.refresh(far)
    assert far.phone == PHONE
