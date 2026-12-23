"""P-38 · leads de clientes que Meta entrega sin teléfono (nombre de usuario de WhatsApp), solo con su contacto."""
import json
import time
import uuid

from sqlalchemy import select

from app import ai
from app.models import Lead, WaContact
from app.routers import whatsapp
from app.routers.whatsapp_portal import address_of, contacts_of
from tests.test_sprint10 import PHONE, env, tool  # noqa: F401


def _contact(db, env, user_id="MX.1", tenant=None, **values):  # noqa: F811
    tid = tenant or env["tid"]
    contact = WaContact(tenant_id=tid, channel_id=whatsapp.simulator_channel(db, tid).id, wa_user_id=user_id, **values)
    db.add(contact)
    db.commit()
    return contact


def _find(client, tid, contact_id=None, phone=None, **args):
    raw = json.dumps({"exp": int(time.time()) + 60, "tenant_id": str(tid), "phone": phone, "contact_id": str(contact_id) if contact_id else None,
                      "args": args}).encode()
    return client.post("/api/v1/internal/whatsapp/tools/find-or-create-lead", content=raw, headers={"X-Signature": ai.sign(raw)})


def test_cada_contacto_sin_telefono_tiene_su_lead_y_un_reintento_no_lo_duplica(client, db, env):  # noqa: F811
    ana, beto = _contact(db, env), _contact(db, env, "MX.2")
    first = _find(client, env["tid"], ana.id, first_name="Ana", event_type="BODA").json()
    other = _find(client, env["tid"], beto.id, first_name="Beto").json()
    again = _find(client, env["tid"], ana.id, guest_count=200).json()
    assert first["lead_id"] == again["lead_id"] != other["lead_id"]
    assert (again["event_type"], again["guest_count"]) == ("BODA", 200)
    out = client.get(f"/api/v1/crm/leads/{first['lead_id']}", headers=env["h"]).json()
    assert (out["first_name"], out["phone"], out["source"]) == ("Ana", None, "WHATSAPP")


def test_sin_telefono_ni_contacto_del_salon_no_se_crea_nada(client, db, env, make_user):  # noqa: F811
    stranger, _ = make_user()
    ajeno = _contact(db, env, tenant=stranger.tenant_id)
    assert _find(client, env["tid"]).status_code == 422
    assert _find(client, env["tid"], ajeno.id).status_code == 422
    assert db.scalars(select(Lead).where(Lead.phone.is_(None))).all() == []


def test_cuando_whatsapp_muestra_su_telefono_se_completa_el_mismo_lead(client, db, env):  # noqa: F811
    ana = _contact(db, env)
    lead = _find(client, env["tid"], ana.id, first_name="Ana").json()
    db.refresh(ana)
    ana.phone = PHONE  # lo que hace el broker al recibir los dos datos juntos
    db.commit()
    assert _find(client, env["tid"], phone=PHONE).json()["lead_id"] == lead["lead_id"]
    assert client.get(f"/api/v1/crm/leads/{lead['lead_id']}", headers=env["h"]).json()["phone"] == PHONE


def test_la_ficha_y_los_envios_van_a_su_conversacion(client, db, env):  # noqa: F811
    ana, beto = _contact(db, env), _contact(db, env, "MX.2")
    lead = _find(client, env["tid"], ana.id, first_name="Ana").json()["lead_id"]
    row = db.get(Lead, uuid.UUID(lead))
    assert [c.id for c in contacts_of(db, row)] == [ana.id]  # beto, sin lead ni teléfono, no se cuela
    base = f"/api/v1/whatsapp/leads/{lead}/conversation"
    assert client.post(f"{base}/mode", json={"mode": "HUMAN"}, headers=env["h"]).status_code == 200
    assert client.post(f"{base}/messages", json={"text": "Hola"}, headers=env["h"]).status_code == 200
    assert env["jobs"][-1]["contact_id"] == str(ana.id) and "phone" not in env["jobs"][-1]
    assert client.patch(f"/api/v1/crm/leads/{lead}", json={"phone": "8112345678"}, headers=env["h"]).status_code == 200
    db.refresh(row)
    assert address_of(db, row) == {"contact_id": str(ana.id)}  # el teléfono capturado a mano no mueve la conversación
    assert beto.lead_id is None


def test_editar_un_lead_sin_telefono_no_obliga_a_ponerlo_ni_lo_marca_duplicado(client, db, env):  # noqa: F811
    a, b = (_find(client, env["tid"], _contact(db, env, u).id, first_name=u).json()["lead_id"] for u in ("MX.1", "MX.2"))
    r = client.patch(f"/api/v1/crm/leads/{a}", json={"phone": None, "last_name": "Pérez"}, headers=env["h"])
    assert r.status_code == 200 and r.json()["possible_duplicates"] == []
    client.patch(f"/api/v1/crm/leads/{b}", json={"phone": PHONE}, headers=env["h"])
    assert client.patch(f"/api/v1/crm/leads/{b}", json={"phone": None}, headers=env["h"]).status_code == 422
