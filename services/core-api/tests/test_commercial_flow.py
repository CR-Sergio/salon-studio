"""Flujo comercial del Sprint 4 · Operativo §2.2 (vigencia), §2.3 (aceptación, anticipo, bloqueo) · DEC "Diseño del Sprint 4".

Incluye las notas aprobadas: vencimiento perezoso de apartados, validación cruzada apartado/evento y un evento por recinto por día.
"""
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.clock import DEFAULT_TIMEZONE, today_in
from app.models import DateHold, Event, HoldStatus, Quotation, Tenant, UserRole
from tests.test_leads import NEW_LEAD

Q = "/api/v1/quotations"
DAY = (today_in(DEFAULT_TIMEZONE) + timedelta(days=200)).isoformat()

def hoy():
    return today_in(DEFAULT_TIMEZONE)  # el hoy del tenant (México), no el del sistema


@pytest.fixture
def env(client, make_user, db):
    admin, h_admin = make_user(role=UserRole.ADMIN)
    _, h = make_user(role=UserRole.SALES, tenant=db.get(Tenant, admin.tenant_id))
    loc = client.post("/api/v1/locations", json={"name": "Salón Gran Imperial"}, headers=h_admin).json()
    item = client.post("/api/v1/catalog/items", json={"sku": "REN", "category": "RENTA_RECINTO", "item_name": "Renta",
                                                      "unit_price": "100000", "charge_unit": "POR_EVENTO"}, headers=h_admin).json()

    def quotation(name="Camila", day=DAY, send=True):
        lead = client.post("/api/v1/crm/leads", json={**NEW_LEAD, "first_name": name, "phone": f"81{uuid.uuid4().int % 10**8:08d}",
                                                      "tentative_date": day, "preferred_location_id": loc["id"]}, headers=h).json()
        q = client.post(Q, json={"lead_id": lead["id"]}, headers=h).json()
        client.post(f"{Q}/{q['id']}/items", json={"catalog_item_id": item["id"], "quantity": "1"}, headers=h)
        if send:
            q = client.post(f"{Q}/{q['id']}/send", headers=h).json()
        return lead, q

    return {"h": h, "h_admin": h_admin, "loc": loc, "quotation": quotation}


def test_enviar_congela_desglose_vigencia_y_etapa(client, env):
    h, h_admin = env["h"], env["h_admin"]
    lead, q = env["quotation"](send=False)
    assert client.post(f"{Q}/{q['id']}/send", headers=h).status_code == 200
    q = client.get(f"{Q}/{q['id']}", headers=h).json()
    assert q["status"] == "SENT" and q["sent_at"] and q["valid_until"] == (hoy() + timedelta(days=7)).isoformat()
    assert q["total"] == "116000.00"  # 100,000 + IVA 16%
    assert client.get(f"/api/v1/crm/leads/{lead['id']}", headers=h).json()["stage"] == "PROPOSAL_SENT"
    # reglas nuevas ya no cambian una propuesta enviada (desglose congelado)
    rules = client.get("/api/v1/business-rules", headers=h_admin).json()
    rules.pop("updated_at")
    client.put("/api/v1/business-rules", json={**rules, "tax_percentage": "0"}, headers=h_admin)
    q = client.get(f"{Q}/{q['id']}", headers=h).json()
    assert q["total"] == "116000.00" and q["breakdown"]["total"] == "116000.00"
    assert client.post(f"{Q}/{q['id']}/send", headers=h).status_code == 409  # ya no es borrador


def test_enviar_pide_conceptos_fecha_y_recinto(client, env):
    h = env["h"]
    lead = client.post("/api/v1/crm/leads", json=NEW_LEAD, headers=h).json()  # sin recinto
    q = client.post(Q, json={"lead_id": lead["id"]}, headers=h).json()
    assert client.post(f"{Q}/{q['id']}/send", headers=h).status_code == 422  # sin conceptos


def test_propuesta_vencida_no_se_acepta(client, env, db):
    h = env["h"]
    _, q = env["quotation"]()
    row = db.get(Quotation, uuid.UUID(q["id"]))
    row.valid_until = hoy() - timedelta(days=1)
    db.commit()
    r = client.post(f"{Q}/{q['id']}/accept", headers=h)
    assert r.status_code == 409 and "venció" in r.json()["detail"]
    assert client.get(f"{Q}/{q['id']}", headers=h).json()["status"] == "EXPIRED"


def test_aceptar_y_anticipo_confirman_el_evento(client, env, db):
    """Operativo §2.3: anticipo (30%) → fecha bloqueada, lead WON, evento creado."""
    h = env["h"]
    lead, q = env["quotation"]()
    qid = q["id"]
    assert client.post(f"{Q}/{qid}/payments", json={"kind": "DEPOSIT", "amount": "1000"}, headers=h).status_code == 409  # sin aceptar
    assert client.post(f"{Q}/{qid}/accept", headers=h).json()["status"] == "ACCEPTED"
    assert client.post(f"{Q}/{qid}/accept", headers=h).status_code == 409

    # apartado previo del mismo lead: al confirmar pasa a CONVERTED
    assert client.post(f"{Q}/{qid}/hold", headers=h).json()["hold_expires_at"]

    # anticipo parcial: todavía no hay evento
    q = client.post(f"{Q}/{qid}/payments", json={"kind": "DEPOSIT", "amount": "10000"}, headers=h).json()
    assert q["event_id"] is None and q["paid_total"] == "10000.00"
    assert client.get(f"/api/v1/crm/leads/{lead['id']}", headers=h).json()["stage"] != "WON"

    # completa el anticipo (30% de 116,000 = 34,800)
    q = client.post(f"{Q}/{qid}/payments", json={"kind": "DEPOSIT", "amount": "24800", "notes": "Transferencia"}, headers=h).json()
    assert q["event_id"] and q["paid_total"] == "34800.00" and q["hold_expires_at"] is None
    event = db.get(Event, uuid.UUID(q["event_id"]))
    assert (event.event_date.isoformat(), str(event.location_id), event.max_capacity, event.title) == (DAY, env["loc"]["id"], 220, "Camila")
    assert db.scalar(select(DateHold.status).where(DateHold.lead_id == uuid.UUID(lead["id"]))) == HoldStatus.CONVERTED
    assert client.get(f"/api/v1/crm/leads/{lead['id']}", headers=h).json()["stage"] == "WON"
    activity = [a["description"] for a in client.get(f"/api/v1/crm/leads/{lead['id']}/activity", headers=h).json()]
    assert any(d.startswith("Anticipo cubierto: evento confirmado") for d in activity)

    # pagos siguientes; no se puede pagar más del total
    client.post(f"{Q}/{qid}/payments", json={"kind": "SECOND", "amount": "46400"}, headers=h)
    assert client.post(f"{Q}/{qid}/payments", json={"kind": "FINAL", "amount": "40000"}, headers=h).status_code == 422
    q = client.post(f"{Q}/{qid}/payments", json={"kind": "FINAL", "amount": "34800"}, headers=h).json()
    assert q["paid_total"] == "116000.00" and len(q["payments"]) == 4
    assert db.scalar(select(Event.id).where(Event.quotation_id == uuid.UUID(qid))) == event.id  # un solo evento


def test_apartado_y_validacion_cruzada(client, env, db):
    """Notas del Sprint 4: apartado de otro lead bloquea; un apartado vencido se libera solo; con evento no se aparta."""
    h = env["h"]
    _, qa = env["quotation"]("Ana")
    _, qb = env["quotation"]("Beto")
    a = client.post(f"{Q}/{qa['id']}/hold", headers=h).json()
    expires = datetime.fromisoformat(a["hold_expires_at"])
    assert timedelta(hours=47) < expires - datetime.now(timezone.utc) <= timedelta(hours=48)  # 48 h de las reglas
    assert client.post(f"{Q}/{qa['id']}/hold", headers=h).json()["hold_expires_at"] == a["hold_expires_at"]  # idempotente

    r = client.post(f"{Q}/{qb['id']}/hold", headers=h)
    assert r.status_code == 409 and "apartada para otro prospecto" in r.json()["detail"]
    assert client.get(f"{Q}/{qb['id']}", headers=h).json()["date_held_by_other"] is True
    # tampoco puede confirmar con anticipo sobre el apartado vigente de otro
    client.post(f"{Q}/{qb['id']}/accept", headers=h)
    r = client.post(f"{Q}/{qb['id']}/payments", json={"kind": "DEPOSIT", "amount": "34800"}, headers=h)
    assert r.status_code == 409 and client.get(f"{Q}/{qb['id']}", headers=h).json()["payments"] == []  # el pago no se guardó

    # vencimiento perezoso: el apartado de Ana ya venció → Beto sí puede
    hold = db.scalar(select(DateHold).where(DateHold.status == HoldStatus.ACTIVE))
    hold.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.commit()
    q = client.post(f"{Q}/{qb['id']}/payments", json={"kind": "DEPOSIT", "amount": "34800"}, headers=h).json()
    assert q["event_id"]
    db.expire_all()
    assert db.get(DateHold, hold.id).status == HoldStatus.EXPIRED

    # con evento confirmado, nadie más aparta ni confirma ese día en ese recinto
    _, qc = env["quotation"]("Carla")
    r = client.post(f"{Q}/{qc['id']}/hold", headers=h)
    assert r.status_code == 409 and "evento confirmado" in r.json()["detail"]


def test_flujo_aislado_por_tenant(client, env, make_user):
    _, q = env["quotation"]()
    _, h_other = make_user(role=UserRole.ADMIN)
    for path in ("send", "accept", "hold"):
        assert client.post(f"{Q}/{q['id']}/{path}", headers=h_other).status_code == 404
    assert client.post(f"{Q}/{q['id']}/payments", json={"kind": "DEPOSIT", "amount": "1"}, headers=h_other).status_code == 404
    assert client.get(f"{Q}/{q['id']}/payments", headers=h_other).status_code == 404


def test_validacion_de_pagos(client, env):
    h = env["h"]
    _, q = env["quotation"]()
    client.post(f"{Q}/{q['id']}/accept", headers=h)
    for bad in ({"kind": "DEPOSIT", "amount": "0"}, {"kind": "PROPINA", "amount": "10"}, {"kind": "DEPOSIT", "amount": "1.234"}):
        assert client.post(f"{Q}/{q['id']}/payments", json=bad, headers=h).status_code == 422, bad
    assert Decimal(client.get(f"{Q}/{q['id']}", headers=h).json()["paid_total"]) == 0


def test_pagos_simultaneos_no_pasan_del_total(client, env):
    """La fila de la cotización se bloquea: de dos pagos simultáneos de 70% cada uno, solo entra uno."""
    from concurrent.futures import ThreadPoolExecutor

    h = env["h"]
    _, q = env["quotation"]()
    client.post(f"{Q}/{q['id']}/accept", headers=h)
    pay = lambda _: client.post(f"{Q}/{q['id']}/payments", json={"kind": "DEPOSIT", "amount": "81200"}, headers=h).status_code  # noqa: E731
    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = sorted(pool.map(pay, range(2)))
    assert codes == [201, 422]
    assert client.get(f"{Q}/{q['id']}", headers=h).json()["paid_total"] == "81200.00"


@pytest.mark.parametrize("taken_by", ["HOLD", "EVENT"])
def test_b04_con_la_fecha_tomada_por_otro_responde_lo_mismo_que_ve_a03(client, env, taken_by):
    """B04 no se queda en "Por aceptar": la aceptación se guarda, sin apartado, y API, B04 y A03 dicen que la fecha ya no está."""
    from app import proposals
    h = env["h"]
    _, qa = env["quotation"]("Ana")
    client.post(f"{Q}/{qa['id']}/hold", headers=h)
    if taken_by == "EVENT":
        client.post(f"{Q}/{qa['id']}/accept", headers=h)
        assert client.post(f"{Q}/{qa['id']}/payments", json={"kind": "DEPOSIT", "amount": "34800"}, headers=h).json()["event_id"]
    lead_b, qb = env["quotation"]("Beto")
    token = proposals.sign(uuid.UUID(qb["id"]))

    r = client.post(f"/api/v1/public/proposals/{token}/accept", json={"accept_terms": True})
    assert r.status_code == 200, r.text
    assert (r.json()["status"], r.json()["date_held_by_other"], r.json()["hold_expires_at"]) == ("ACCEPTED", True, None)
    assert client.get(f"/api/v1/public/proposals/{token}").json()["date_held_by_other"] is True
    a03 = client.get(f"{Q}?lead_id={lead_b['id']}", headers=h).json()
    assert [(q["status"], q["date_held_by_other"]) for q in a03] == [("ACCEPTED", True)]
