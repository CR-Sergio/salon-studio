"""B04 · lo que la propuesta en línea le dice al cliente (issue #104; Operativo §2.3, DEC #3 y 06/11/2026)."""
import uuid

from sqlalchemy import select

from app import modules, proposals
from app.models import LeadActivity
from tests.test_commercial_flow import Q, env  # noqa: F401

NO_DISPONIBLE = "Esta propuesta ya no está disponible. Escribe a tu asesor."
YA_CONFIRMADA = "Tu fecha ya está confirmada con otra cotización. Escribe a tu asesor."


def _link(q):
    return f"/api/v1/public/proposals/{proposals.sign(uuid.UUID(q['id']))}"


def test_lead_archivado_no_ofrece_ni_acepta_la_propuesta(client, env):  # noqa: F811
    lead, q = env["quotation"]("Camila")
    assert client.get(_link(q)).json()["unavailable"] is False
    assert client.delete(f"/api/v1/crm/leads/{lead['id']}", headers=env["h_admin"]).status_code == 204
    assert client.get(_link(q)).json()["unavailable"] is True
    r = client.post(f"{_link(q)}/accept", json={"accept_terms": True})
    assert (r.status_code, r.json()["detail"]) == (409, NO_DISPONIBLE)


def test_la_cotizacion_anterior_del_mismo_cliente_no_culpa_a_otra_persona(client, db, env):  # noqa: F811
    h = env["h"]
    lead, v1 = env["quotation"]("Camila")
    v2 = client.post(Q, json={"lead_id": lead["id"]}, headers=h).json()
    item = client.get("/api/v1/catalog/items", headers=h).json()[0]
    client.post(f"{Q}/{v2['id']}/items", json={"catalog_item_id": item["id"], "quantity": "1"}, headers=h)
    client.post(f"{Q}/{v2['id']}/send", headers=h)
    client.post(f"{Q}/{v2['id']}/accept", headers=h)
    assert client.post(f"{Q}/{v2['id']}/payments", json={"kind": "DEPOSIT", "amount": "34800"}, headers=h).json()["event_id"]

    b04 = client.get(_link(v1)).json()
    assert (b04["date_held_by_other"], b04["date_confirmed_elsewhere"]) == (False, True)
    a06 = client.get(f"{Q}/{v1['id']}", headers=h).json()
    assert (a06["date_held_by_other"], a06["date_confirmed_elsewhere"]) == (False, True)
    r = client.post(f"{_link(v1)}/accept", json={"accept_terms": True})
    assert (r.status_code, r.json()["detail"]) == (409, YA_CONFIRMADA)
    r = client.post(f"{Q}/{v1['id']}/accept", headers=h)  # una pantalla abierta desde antes, en el portal
    assert (r.status_code, r.json()["detail"]) == (409, "La fecha ya está confirmada para este cliente con otra cotización")
    assert not db.scalars(select(LeadActivity).where(LeadActivity.description.ilike("%otro prospecto%"))).all()
    assert client.get(_link(v2)).json()["date_confirmed_elsewhere"] is False


def test_sin_whatsapp_la_propuesta_no_promete_mensajes(client, env, monkeypatch):  # noqa: F811
    _, q = env["quotation"]("Camila")
    monkeypatch.setattr(modules, "FEATURES_DISABLED", set())
    out = client.get(_link(q)).json()
    assert out["whatsapp"] is True and "WhatsApp" in out["payment"]["text"]
    monkeypatch.setattr(modules, "FEATURES_DISABLED", {"WHATSAPP_COMERCIAL"})
    out = client.get(_link(q)).json()
    assert out["whatsapp"] is False and "WhatsApp" not in out["payment"]["text"]
