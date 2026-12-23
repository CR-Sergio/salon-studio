"""P-38 · de qué lead es la conversación cuando WhatsApp muestra el teléfono de alguien que ya tenía otro lead."""
import json
import time
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest

from app import ai
from app.models import (Event, EventStatus, EventType, Guest, Invitation, Lead, LeadStage, Location, Quotation, QuotationStatus, WaChannel, WaContact)
from app.routers import whatsapp
from app.routers.whatsapp_portal import address_of
from tests.test_cliente_sin_telefono import _contact, _find
from tests.test_sprint10 import DAY, PHONE, _activity, env, tool  # noqa: F401


NEW_PHONE = "+528199990001"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _portal(client, env, name="Portal", phone=PHONE, **values):  # noqa: F811
    r = client.post("/api/v1/crm/leads", json={"first_name": name, "phone": phone, **values}, headers=env["h"])
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _settle(client, env, contact, **news):  # noqa: F811
    r = tool(client, "settle-contact", env["tid"], contact_id=str(contact.id), **news)
    assert r.status_code == 200, r.text


def _merged(client, db, env, kept, extra):  # noqa: F811
    """El broker juntó las dos conversaciones en un contacto ligado a `kept`."""
    contact = _contact(db, env, "MX.9", phone=PHONE, lead_id=uuid.UUID(kept))
    for _ in range(2):  # un reintento no cambia el resultado
        _settle(client, env, contact, merged_contacts=[], merged_leads=[extra])
    db.refresh(contact)
    out = _find(client, env["tid"], phone=PHONE).json()
    assert out["lead_id"] == str(contact.lead_id)
    return out


@pytest.mark.parametrize("other", ["capturado a mano", "lead del portal"])
def test_al_mostrar_su_telefono_sigue_en_el_lead_de_su_conversacion(client, db, env, other):  # noqa: F811
    ana = _contact(db, env)
    mine = _find(client, env["tid"], ana.id, first_name="Ana", event_type="BODA").json()["lead_id"]
    if other == "capturado a mano":
        client.patch(f"/api/v1/crm/leads/{mine}", json={"phone": "8187654321"}, headers=env["h"])
    else:
        _portal(client, env)
    db.refresh(ana)
    ana.phone = PHONE
    db.commit()
    for _ in range(2):
        assert _find(client, env["tid"], phone=PHONE).json()["lead_id"] == mine


def test_un_cliente_ganado_que_vuelve_sigue_en_su_lead_mas_nuevo(client, db, env):  # noqa: F811
    old = _portal(client, env, "Boda anterior")
    db.add(WaContact(tenant_id=env["tid"], channel_id=whatsapp.simulator_channel(db, env["tid"]).id, phone=PHONE, lead_id=uuid.UUID(old)))
    db.get(Lead, uuid.UUID(old)).stage = LeadStage.WON
    db.commit()
    new = _portal(client, env, "Aniversario")
    assert _find(client, env["tid"], phone=PHONE).json()["lead_id"] == new


def test_el_lead_que_sobra_deja_sus_datos_y_una_nota(client, db, env):  # noqa: F811
    ana = _contact(db, env)
    extra = _find(client, env["tid"], ana.id, first_name="Ana", guest_count=180, budget=300000).json()["lead_id"]
    kept = _portal(client, env, "Ana Pérez", guest_count=250)
    out = _merged(client, db, env, kept, extra)
    assert (out["lead_id"], out["guest_count"], out["budget"]) == (kept, 250, "300000.00")
    assert any("misma persona" in a for a in _activity(client, env, extra)) and any("misma persona" in a for a in _activity(client, env, kept))
    assert client.get(f"/api/v1/crm/leads/{extra}", headers=env["h"]).json()["archived_at"] is None  # archivar lo decide el salón


def test_si_el_otro_lead_ya_se_archivo_sigue_el_de_su_conversacion(client, db, env):  # noqa: F811
    extra = _find(client, env["tid"], _contact(db, env).id, first_name="Ana").json()["lead_id"]
    gone = _portal(client, env)
    client.delete(f"/api/v1/crm/leads/{gone}", headers=env["h"])
    out = _merged(client, db, env, gone, extra)
    assert out["lead_id"] == extra
    assert client.get(f"/api/v1/crm/leads/{extra}", headers=env["h"]).json()["phone"] == PHONE


def test_un_lead_de_otro_salon_no_se_junta(client, db, env, make_user):  # noqa: F811
    other, _ = make_user()
    row = Lead(tenant_id=other.tenant_id, first_name="Ajeno", phone=None, guest_count=99)
    db.add(row)
    db.commit()
    assert _merged(client, db, env, _portal(client, env), str(row.id))["guest_count"] is None
    db.refresh(row)
    assert row.phone is None


def test_el_telefono_que_se_completa_es_solo_de_ese_salon(client, db, env, make_user):  # noqa: F811
    other, _ = make_user()
    ajeno = _contact(db, env, tenant=other.tenant_id, phone=PHONE)
    row = Lead(tenant_id=other.tenant_id, first_name="Ajeno", phone=None)
    db.add(row)
    db.flush()
    ajeno.lead_id = row.id
    db.commit()
    _find(client, env["tid"], phone=PHONE)
    db.refresh(row)
    assert row.phone is None


def test_si_el_salon_cambia_de_numero_se_le_escribe_al_telefono_capturado(client, db, env):  # noqa: F811
    ana = _contact(db, env)
    lead = db.get(Lead, uuid.UUID(_find(client, env["tid"], ana.id).json()["lead_id"]))
    client.patch(f"/api/v1/crm/leads/{lead.id}", json={"phone": PHONE}, headers=env["h"])
    db.refresh(lead)
    assert address_of(db, lead) == {"contact_id": str(ana.id)}
    db.get(WaChannel, ana.channel_id).enabled = False
    db.commit()
    assert address_of(db, lead) == {"phone": PHONE}


def test_mas_invitados_que_cualquier_recinto_dice_la_capacidad(client, env):  # noqa: F811
    lead = _portal(client, env)
    out = tool(client, "check-availability", env["tid"], date=DAY, guest_count=600, lead_id=lead).json()
    assert (out["free"], out["max_capacity"]) == ([], 300)


def _quote(db, env, lead_id, event=None):  # noqa: F811
    """Propuesta enviada, o con su evento."""
    q = Quotation(tenant_id=env["tid"], lead_id=uuid.UUID(lead_id), quote_number=f"T-{uuid.uuid4().hex[:6]}",
                  status=QuotationStatus.ACCEPTED if event else QuotationStatus.SENT)
    db.add(q)
    db.flush()
    if event:
        db.get(Lead, q.lead_id).stage = LeadStage.WON
        place = db.query(Location).filter_by(tenant_id=env["tid"]).first()
        row = Event(tenant_id=env["tid"], quotation_id=q.id, location_id=place.id, event_date=date(2027, 5, 1), title="Boda", event_type=EventType.BODA, status=event)
        db.add(row)
        db.flush()
        q = row
    db.commit()
    return q


@pytest.mark.parametrize("event", [None, EventStatus.CONFIRMED])
@pytest.mark.parametrize("holder", ["el del teléfono", "el otro"])
def test_al_juntarse_sigue_el_lead_con_propuesta_o_evento(client, db, env, event, holder):  # noqa: F811
    extra = _find(client, env["tid"], _contact(db, env).id, first_name="Ana").json()["lead_id"]
    kept = _portal(client, env)
    best, other = (kept, extra) if holder == "el del teléfono" else (extra, kept)
    _quote(db, env, best, event)
    assert _merged(client, db, env, kept, extra)["lead_id"] == best
    assert any("se puede archivar" in a for a in _activity(client, env, other)) and not any("archivar" in a for a in _activity(client, env, best))


def test_con_dos_leads_abiertos_sigue_el_que_tiene_la_propuesta(client, db, env):  # noqa: F811
    first = _portal(client, env, "Con propuesta")
    _quote(db, env, first)
    second = _portal(client, env, "Otra captura")
    db.add(WaContact(tenant_id=env["tid"], channel_id=whatsapp.simulator_channel(db, env["tid"]).id, phone=PHONE, lead_id=uuid.UUID(second)))
    db.commit()
    assert _find(client, env["tid"], phone=PHONE).json()["lead_id"] == first


def test_la_propuesta_y_el_evento_de_otro_salon_no_cuentan(client, db, env, make_user):  # noqa: F811
    other, _ = make_user()
    row = Lead(tenant_id=other.tenant_id, first_name="Ajeno", phone=PHONE)
    db.add(row)
    db.flush()
    _contact(db, env, tenant=other.tenant_id, phone=PHONE, lead_id=row.id)
    assert _find(client, env["tid"], phone=PHONE).json()["lead_id"] != str(row.id)


def _lost(client, env, contact, since=None):  # noqa: F811
    _settle(client, env, contact, lost={PHONE: (since or datetime.now(timezone.utc)).isoformat()})


def test_quien_hereda_un_numero_no_recibe_el_lead_ni_la_propuesta_del_anterior(client, db, env):  # noqa: F811
    old = _portal(client, env, "Ana")
    spare = _portal(client, env, "Ana otra vez")
    _quote(db, env, old)
    ana = _contact(db, env, lead_id=uuid.UUID(old), last_inbound_at=datetime.now(timezone.utc))
    _contact(db, env, "MX.2", phone=PHONE)
    _lost(client, env, ana)
    beto = _find(client, env["tid"], phone=PHONE, first_name="Beto").json()
    assert beto["lead_id"] not in (old, spare) and beto["first_name"] == "Beto"
    db.expire_all()
    for enabled in (True, False):
        db.get(WaChannel, ana.channel_id).enabled = enabled
        db.commit()
        assert address_of(db, db.get(Lead, uuid.UUID(old))) == {"contact_id": str(ana.id)}  # nunca al número de Beto


def test_el_lead_capturado_despues_del_cambio_es_de_quien_heredo_el_numero(client, db, env):  # noqa: F811
    since = datetime.now(timezone.utc)
    beto = _portal(client, env, "Beto")
    ana = _contact(db, env)
    _contact(db, env, "MX.2", phone=PHONE)
    _lost(client, env, ana, since)
    assert _find(client, env["tid"], phone=PHONE).json()["lead_id"] == beto
    db.refresh(ana)
    ana.phone = NEW_PHONE
    db.commit()
    _settle(client, env, ana, shown=[NEW_PHONE])
    assert client.get(f"/api/v1/crm/leads/{beto}", headers=env["h"]).json()["phone"] == PHONE


def _guest(db, env, client, phone=PHONE, name="Ana"):  # noqa: F811
    event = _quote(db, env, _portal(client, env, "Anfitriona", "8110000001"), EventStatus.CONFIRMED)
    event.event_date = date.today() + timedelta(days=200)
    guest = Guest(event_id=event.id, first_name=name, phone=phone)
    db.add(guest)
    db.flush()
    db.add(Invitation(guest_id=guest.id, sent_at=datetime.now(timezone.utc)))
    db.commit()
    return guest


def _guests_api(client, env, path, **body):  # noqa: F811
    raw = json.dumps({"exp": int(time.time()) + 60, "tenant_id": str(env["tid"]), **body}).encode()
    return client.post(f"/api/v1/internal/whatsapp/guests/{path}", content=raw, headers={"X-Signature": ai.sign(raw)})


def test_quien_hereda_el_numero_de_un_invitado_no_es_ese_invitado(client, db, env, make_user):  # noqa: F811
    guest = _guest(db, env, client)
    other, _ = make_user()
    far = _far_guest(db, other.tenant_id)
    ana = _contact(db, env)
    for _ in range(2):
        _lost(client, env, ana)
    db.expire_all()
    assert (guest.phone, guest.address, far.phone) == (None, {"contact_id": str(ana.id)}, PHONE)
    assert _guests_api(client, env, "context", phone=PHONE).json() == {"guest": None}
    assert _guests_api(client, env, "notes", phone=PHONE, kind="ALLERGY", detail="nuez").status_code == 404
    assert _guests_api(client, env, "context", contact_id=str(ana.id)).json()["guest"]["id"] == str(guest.id)
    assert _guests_api(client, env, "notes", contact_id=str(ana.id), kind="ALLERGY", detail="nuez").status_code == 200
    ana.phone = NEW_PHONE
    db.commit()
    _settle(client, env, ana, shown=[NEW_PHONE])
    db.expire_all()
    assert (guest.phone, guest.wa_contact_id) == (NEW_PHONE, None)


def _far_guest(db, tenant_id):
    """Un invitado de otro salón con el mismo teléfono."""
    lead = Lead(tenant_id=tenant_id, first_name="Ajeno", phone=PHONE)
    place = Location(tenant_id=tenant_id, name="Otro salón")
    db.add_all([lead, place])
    db.flush()
    q = Quotation(tenant_id=tenant_id, lead_id=lead.id, quote_number="X-1", status=QuotationStatus.ACCEPTED)
    db.add(q)
    db.flush()
    event = Event(tenant_id=tenant_id, quotation_id=q.id, location_id=place.id, event_date=date(2027, 5, 1), title="Otra")
    db.add(event)
    db.flush()
    guest = Guest(event_id=event.id, first_name="Ajeno", phone=PHONE)
    db.add(guest)
    db.commit()
    return guest


def test_cambiar_de_numero_no_toca_a_los_invitados_de_otro_salon(client, db, env, make_user):  # noqa: F811
    other, _ = make_user()
    far = _far_guest(db, other.tenant_id)
    _settle(client, env, _contact(db, env, phone=NEW_PHONE), previous_phones={PHONE: _now()})
    db.refresh(far)
    assert far.phone == PHONE


def test_un_invitado_nuevo_con_el_numero_heredado_se_queda_con_el(client, db, env):  # noqa: F811
    mine = _guest(db, env, client)
    ana = _contact(db, env)
    _lost(client, env, ana)
    db.expire_all()
    yolanda = Guest(event_id=mine.event_id, first_name="Yolanda", phone=PHONE)
    db.add(yolanda)
    ana.phone = NEW_PHONE
    db.commit()
    _settle(client, env, ana, shown=[NEW_PHONE])
    db.expire_all()
    assert (mine.phone, yolanda.phone) == (NEW_PHONE, PHONE)


def test_si_su_conversacion_se_junta_con_otra_la_invitacion_va_con_ella(client, db, env):  # noqa: F811
    guest = _guest(db, env, client)
    ana = _contact(db, env)
    _lost(client, env, ana)
    old_id = ana.id
    db.delete(ana)
    kept = _contact(db, env, "MX.7", phone=NEW_PHONE)
    _settle(client, env, kept, merged_contacts=[str(old_id)])
    db.expire_all()
    assert (guest.phone, guest.wa_contact_id) == (NEW_PHONE, None)


def test_el_aviso_del_broker_pide_firma(client, env):  # noqa: F811
    raw = json.dumps({"exp": int(time.time()) + 60, "tenant_id": str(env["tid"]), "args": {"contact_id": str(uuid.uuid4())}}).encode()
    for headers in ({}, {"X-Signature": "0" * 64}, env["h"]):
        assert client.post("/api/v1/internal/whatsapp/tools/settle-contact", content=raw, headers=headers).status_code == 401


def test_al_cambiar_de_numero_se_actualizan_su_lead_y_sus_invitaciones(client, db, env, make_user):  # noqa: F811
    mine, his = _portal(client, env, "Ana"), _portal(client, env, "Beto")
    event = _quote(db, env, mine, EventStatus.CONFIRMED)
    other, _ = make_user()
    far = Lead(tenant_id=other.tenant_id, first_name="Ajeno", phone=PHONE)
    guest = Guest(event_id=event.id, first_name="Ana", phone=PHONE)
    db.add_all([far, guest])
    ana = _contact(db, env, phone=NEW_PHONE, lead_id=uuid.UUID(mine))
    _contact(db, env, "MX.2", phone=PHONE, lead_id=uuid.UUID(his))
    for _ in range(2):
        _settle(client, env, ana, previous_phones={PHONE: _now()})
    db.expire_all()
    assert [db.get(Lead, uuid.UUID(x)).phone for x in (mine, his)] == [NEW_PHONE, PHONE]
    assert (far.phone, guest.phone) == (PHONE, NEW_PHONE)


def test_si_el_numero_nuevo_ya_estaba_en_la_lista_no_falla(client, db, env):  # noqa: F811
    event = _quote(db, env, _portal(client, env), EventStatus.CONFIRMED)
    rows = [Guest(event_id=event.id, first_name="Ana", phone=p) for p in (PHONE, NEW_PHONE)]
    db.add_all(rows)
    _settle(client, env, _contact(db, env, phone=NEW_PHONE), previous_phones={PHONE: _now()})
    db.expire_all()
    assert [r.phone for r in rows] == [PHONE, NEW_PHONE]


def test_un_contacto_de_otro_salon_no_se_toca(client, db, env, make_user):  # noqa: F811
    other, _ = make_user()
    lead = Lead(tenant_id=other.tenant_id, first_name="Ajeno", phone=PHONE)
    db.add(lead)
    db.flush()
    _settle(client, env, _contact(db, env, tenant=other.tenant_id, phone=NEW_PHONE, lead_id=lead.id), previous_phones={PHONE: _now()})
    db.refresh(lead)
    assert lead.phone == PHONE


def test_con_el_telefono_corregido_quien_tiene_el_equivocado_no_es_ese_cliente(client, db, env):  # noqa: F811
    marta = _portal(client, env, "Marta")
    carla = db.get(Lead, uuid.UUID(_portal(client, env, "Carla")))
    _quote(db, env, str(carla.id))
    wrong = _contact(db, env, None, phone=PHONE, lead_id=carla.id)  # lo creó un envío del portal; nadie había escrito desde ahí
    client.patch(f"/api/v1/crm/leads/{carla.id}", json={"phone": NEW_PHONE}, headers=env["h"])
    db.refresh(carla)
    assert address_of(db, carla) == {"phone": NEW_PHONE}
    wrong.last_inbound_at = datetime.now(timezone.utc)
    db.commit()
    assert _find(client, env["tid"], phone=PHONE).json()["lead_id"] == marta
    assert address_of(db, carla) == {"phone": NEW_PHONE}


def test_si_ya_habia_escrito_desde_ahi_la_conversacion_sigue_en_su_lead(client, db, env):  # noqa: F811
    lead = db.get(Lead, uuid.UUID(_portal(client, env)))
    _contact(db, env, None, phone=PHONE, lead_id=lead.id, last_inbound_at=datetime.now(timezone.utc))
    client.patch(f"/api/v1/crm/leads/{lead.id}", json={"phone": NEW_PHONE}, headers=env["h"])
    db.refresh(lead)
    assert address_of(db, lead) == {"phone": PHONE}


def test_el_tipo_de_evento_solo_cambia_si_el_cliente_se_corrige(client, env):  # noqa: F811
    _find(client, env["tid"], phone=PHONE, event_type="BODA")
    assert _find(client, env["tid"], phone=PHONE, event_type="ANIVERSARIO").json()["event_type"] == "BODA"
    assert _find(client, env["tid"], phone=PHONE, event_type="ANIVERSARIO", corrects_type=True).json()["event_type"] == "ANIVERSARIO"


@pytest.mark.parametrize("news", ["lost", "previous_phones"])
def test_lo_capturado_despues_del_cambio_es_de_la_otra_persona(client, db, env, news):  # noqa: F811
    since = _now()
    beto = _guest(db, env, client, name="Beto")
    ana = _contact(db, env, phone=NEW_PHONE if news == "previous_phones" else None)
    _settle(client, env, ana, **{news: {PHONE: since}})
    db.refresh(beto)
    assert (beto.phone, beto.wa_contact_id) == (PHONE, None)


def test_perder_el_numero_no_toca_los_leads_de_otro_salon_ni_de_otra_conversacion(client, db, env, make_user):  # noqa: F811
    other, _ = make_user()
    far = Lead(tenant_id=other.tenant_id, first_name="Ajeno", phone=PHONE)
    db.add(far)
    his = _portal(client, env, "Beto")
    _contact(db, env, "MX.2", phone=PHONE, lead_id=uuid.UUID(his))
    ana = _contact(db, env)
    _lost(client, env, ana)
    db.expire_all()
    assert (far.phone, db.get(Lead, uuid.UUID(his)).phone) == (PHONE, PHONE)


def test_mostrar_su_numero_no_pisa_el_telefono_que_capturo_el_vendedor(client, db, env):  # noqa: F811
    lead = _portal(client, env, "Ana", "8110000002")
    _settle(client, env, _contact(db, env, phone=NEW_PHONE, lead_id=uuid.UUID(lead)), previous_phones={PHONE: _now()})
    assert client.get(f"/api/v1/crm/leads/{lead}", headers=env["h"]).json()["phone"] == "+528110000002"


def test_dos_filas_del_mismo_invitado_en_un_evento_no_detienen_el_aviso(client, db, env):  # noqa: F811
    guest = _guest(db, env, client)
    ana = _contact(db, env, phone=NEW_PHONE)
    twin = Guest(event_id=guest.event_id, first_name="Ana otra vez", wa_contact_id=ana.id)
    guest.phone, guest.wa_contact_id = None, ana.id
    db.add(twin)
    db.commit()
    _settle(client, env, ana, shown=[NEW_PHONE])
    db.expire_all()
    assert sorted([guest.phone or "", twin.phone or ""]) == ["", NEW_PHONE]
