"""P-38 · de qué lead es la conversación cuando WhatsApp muestra el teléfono de alguien que ya tenía otro lead."""
import json
import time
import uuid

import pytest

from app import ai
from app.models import Lead, LeadStage, WaChannel, WaContact
from app.routers import whatsapp
from app.routers.whatsapp_portal import address_of
from tests.test_cliente_sin_telefono import _contact, _find
from tests.test_sprint10 import DAY, PHONE, _activity, env, tool  # noqa: F401


def _portal(client, env, name="Portal", phone=PHONE, **values):  # noqa: F811
    r = client.post("/api/v1/crm/leads", json={"first_name": name, "phone": phone, **values}, headers=env["h"])
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _merged(client, env, extra, **args):  # noqa: F811
    raw = json.dumps({"exp": int(time.time()) + 60, "tenant_id": str(env["tid"]), "phone": PHONE, "merged_lead_id": extra, "args": args}).encode()
    r = client.post("/api/v1/internal/whatsapp/tools/find-or-create-lead", content=raw, headers={"X-Signature": ai.sign(raw)})
    assert r.status_code == 200, r.text
    return r.json()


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
    out = _merged(client, env, extra)
    assert (out["lead_id"], out["guest_count"], out["budget"]) == (kept, 250, "300000.00")
    assert any("misma persona" in a for a in _activity(client, env, extra)) and any("misma persona" in a for a in _activity(client, env, kept))
    assert client.get(f"/api/v1/crm/leads/{extra}", headers=env["h"]).json()["archived_at"] is None  # archivar lo decide el salón


def test_si_el_otro_lead_ya_se_archivo_sigue_el_de_su_conversacion(client, db, env):  # noqa: F811
    extra = _find(client, env["tid"], _contact(db, env).id, first_name="Ana").json()["lead_id"]
    client.delete(f"/api/v1/crm/leads/{_portal(client, env)}", headers=env["h"])
    out = _merged(client, env, extra)
    assert out["lead_id"] == extra
    assert client.get(f"/api/v1/crm/leads/{extra}", headers=env["h"]).json()["phone"] == PHONE


def test_un_lead_de_otro_salon_no_se_junta(client, db, env, make_user):  # noqa: F811
    other, _ = make_user()
    row = Lead(tenant_id=other.tenant_id, first_name="Ajeno", phone=None, guest_count=99)
    db.add(row)
    db.commit()
    assert _merged(client, env, str(row.id))["guest_count"] is None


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
