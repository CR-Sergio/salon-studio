"""Sprint 10b · correcciones del Sprint 10: autor de la bitácora, aceptante de B04 y enlace del anfitrión en la demo."""
import pytest
import uuid

from app import proposals
from app.models import LeadActivity
from sqlalchemy import select
from tests.test_sprint10 import DAY, _c01, _sent_quotation, env, tool  # noqa: F401  (fixture)


def _rows(db, lead_id):
    return db.scalars(select(LeadActivity).where(LeadActivity.lead_id == uuid.UUID(str(lead_id)))).all()


def test_acciones_del_bot_no_llevan_a_un_usuario_como_autor(client, env, db):
    lead = _c01(client, env)
    tool(client, "hold-date", env["tid"], lead_id=lead["lead_id"], date=DAY, location_id=env["loc"]["id"])
    rows = _rows(db, lead["lead_id"])
    assert rows and all(r.user_id is None for r in rows), [(r.user_id, r.description) for r in rows]
    assert all(r.description.startswith("Bot de WhatsApp:") for r in rows)
    assert sum("apartó" in r.description.lower() for r in rows) == 1  # un solo renglón del apartado


def test_aceptacion_en_linea_no_lleva_a_un_usuario_como_autor(client, env, db):
    lead, q = _sent_quotation(client, env)
    lead_id = lead["lead_id"]
    before = {r.id for r in _rows(db, lead_id)}
    client.post(f"/api/v1/public/proposals/{proposals.sign(uuid.UUID(q['id']))}/accept", json={"accept_terms": True})
    new = [r for r in _rows(db, lead_id) if r.id not in before]
    assert new and all(r.user_id is None for r in new), [(r.user_id, r.description) for r in new]


# ---------- enlace del anfitrión en la demo ----------
import httpx  # noqa: E402

from app.models import WaMessage  # noqa: E402
from app.routers import whatsapp  # noqa: E402
from tests.test_sprint10 import PHONE, _conversation  # noqa: E402

FULL = "https://demo.example/anfitrion/acceso/AbC_12-x9"


def _masked_message(client, env, db):
    lead = _c01(client, env)
    contact = _conversation(db, env, lead["lead_id"])
    db.add(WaMessage(tenant_id=env["tid"], channel_id=contact.channel_id, contact_id=contact.id, direction="OUT", sender="BOT", kind="text",
                     provider_message_id="wamid.SIMOUT.abc", body={"type": "text", "text": {"body": "Entra: https://demo.example/anfitrion/acceso/•••"}},
                     status="SENT"))
    db.commit()
    return lead


def test_telefono_simulado_ve_el_enlace_completo_y_a03_no(client, env, db, monkeypatch):
    lead = _masked_message(client, env, db)
    asked = []

    def broker(path, payload, timeout=30):
        asked.append((path, payload["provider_message_ids"]))
        return httpx.Response(200, json={"wamid.SIMOUT.abc": {"type": "text", "text": {"body": f"Entra: {FULL}"}}})

    monkeypatch.setattr(whatsapp, "_signed_post", broker)
    sim = client.get("/api/v1/whatsapp/simulator/messages", params={"phone": PHONE}, headers=env["h"]).json()
    assert FULL in str(sim) and asked == [("/internal/simulator/raw", ["wamid.SIMOUT.abc"])]
    a03 = client.get(f"/api/v1/whatsapp/leads/{lead['lead_id']}/conversation", headers=env["h"]).text
    assert "AbC_12-x9" not in a03 and "•••" in a03


def test_sin_simulador_el_enlace_nunca_aparece_completo(client, env, db, monkeypatch):
    lead = _masked_message(client, env, db)
    monkeypatch.setattr(whatsapp, "WHATSAPP_SIMULATOR", False)
    monkeypatch.setattr(whatsapp, "_signed_post", lambda *a, **k: pytest.fail("no se debe pedir el enlace sin simulador"))
    assert client.get("/api/v1/whatsapp/simulator/messages", params={"phone": PHONE}, headers=env["h"]).status_code == 404
    a03 = client.get(f"/api/v1/whatsapp/leads/{lead['lead_id']}/conversation", headers=env["h"]).text
    assert "AbC_12-x9" not in a03


# ---------- quién aceptó la propuesta (riesgo L2) ----------
def test_b04_guarda_quien_acepto_ip_y_navegador(client, env, db):
    lead, q = _sent_quotation(client, env)
    client.post(f"/api/v1/public/proposals/{proposals.sign(uuid.UUID(q['id']))}/accept", json={"accept_terms": True},
                headers={"User-Agent": "Mozilla/5.0 (iPhone) Prueba"})
    got = [x for x in client.get("/api/v1/quotations", params={"lead_id": lead["lead_id"]}, headers=env["h"]).json() if x["id"] == q["id"]][0]
    assert got["acceptance"] == {"by": "ONLINE", "user_id": None, "ip": "testclient", "user_agent": "Mozilla/5.0 (iPhone) Prueba"}


def test_aceptacion_en_el_portal_guarda_al_usuario(client, env, db):
    lead, q = _sent_quotation(client, env)
    client.post(f"/api/v1/quotations/{q['id']}/accept", headers={**env["h"], "User-Agent": "Portal/1"})
    got = client.get(f"/api/v1/quotations/{q['id']}", headers=env["h"]).json()["acceptance"]
    assert (got["by"], got["user_id"], got["user_agent"]) == ("USER", str(env["user"].id), "Portal/1")


# ---------- canal del simulador: dos peticiones a la vez no chocan (visto en verify el 21/11/2026) ----------
def test_dos_peticiones_que_crean_el_canal_a_la_vez_no_fallan(client, env, db):
    from sqlalchemy.orm import Session
    from app.models import WaChannel
    other = Session(db.get_bind())
    first = whatsapp.simulator_channel(other, env["tid"])  # otra petición lo creó entre nuestro SELECT y nuestro INSERT
    other.close()
    real_scalar, calls = db.scalar, []

    def stale_scalar(stmt, *a, **k):  # nuestro primer SELECT todavía no lo ve
        calls.append(1)
        return None if len(calls) == 1 else real_scalar(stmt, *a, **k)

    db.scalar = stale_scalar
    try:
        again = whatsapp.simulator_channel(db, env["tid"])
    finally:
        db.scalar = real_scalar
    assert again.id == first.id
    assert db.query(WaChannel).filter_by(tenant_id=env["tid"], provider="SIMULATOR").count() == 1


# ---------- límite de enlaces públicos detrás del proxy local (interrogate Sprint 11, 21/11/2026) ----------
def test_enlaces_publicos_basura_desde_el_proxy_local_no_bloquean_a_los_demas(env):
    """Sin TRUSTED_PROXIES todo llega por el proxy de Next desde loopback: 20 enlaces basura no deben dejar fuera de B04
    ni del acceso del anfitrión a todos los clientes (la misma regla que el login, `ratelimit.is_shared`)."""
    from fastapi.testclient import TestClient
    from app.main import app
    client = TestClient(app)
    _, q = _sent_quotation(client, env)
    client.post(f"/api/v1/public/proposals/{proposals.sign(uuid.UUID(q['id']))}/accept", json={"accept_terms": True})
    client.post(f"/api/v1/quotations/{q['id']}/payments", json={"kind": "DEPOSIT", "amount": q["breakdown"]["payments"][0]["amount"]},
                headers=env["h"])
    host_token = env["jobs"][-1]["text"].split("/anfitrion/acceso/")[1]
    proxy = TestClient(app, client=("127.0.0.1", 50000))
    for i in range(20):
        proxy.get(f"/api/v1/public/proposals/basura{i}")
    assert proxy.get(f"/api/v1/public/proposals/{proposals.sign(uuid.UUID(q['id']))}").status_code == 200
    assert proxy.get(f"/api/v1/public/host-invites/{host_token}").status_code == 200
    real_ip = TestClient(app, client=("203.0.113.9", 50000))  # una IP real sí se limita
    for i in range(20):
        real_ip.get(f"/api/v1/public/host-invites/basura{i}")
    assert real_ip.get(f"/api/v1/public/host-invites/{host_token}").status_code == 429
