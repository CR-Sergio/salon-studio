"""P-43 · un cliente que repite con el mismo correo · issue #22 · DEC 21/12/2026 (bucle)."""
import uuid
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select

from app import modules
from app.clock import DEFAULT_TIMEZONE, today_in
from app.models import HostInvite, Lead, LeadStage, Tenant, User, UserRole
from app.routers import whatsapp, whatsapp_portal
from tests.test_commercial_flow import Q, env  # noqa: F401

DAY_2 = (today_in(DEFAULT_TIMEZONE) + timedelta(days=230)).isoformat()


@pytest.fixture
def jobs(monkeypatch):
    monkeypatch.setattr(modules, "FEATURES_DISABLED", set())
    monkeypatch.setattr(whatsapp, "WHATSAPP_SIMULATOR", True)
    sent = []

    def broker(path, payload, timeout=30):
        sent.append(payload)
        return httpx.Response(200, json={"ok": True, "message_id": str(uuid.uuid4())}, request=httpx.Request("POST", "http://broker" + path))

    monkeypatch.setattr(whatsapp_portal, "_signed_post", broker)
    return sent


def _won(client, db, env, email, name, day=None):  # noqa: F811
    lead, q = env["quotation"](name, *([day] if day else []))
    db.query(Lead).filter(Lead.id == uuid.UUID(lead["id"])).update({"email": email})
    db.commit()
    client.post(f"{Q}/{q['id']}/accept", headers=env["h"])
    r = client.post(f"{Q}/{q['id']}/payments", json={"kind": "DEPOSIT", "amount": "34800"}, headers=env["h"])
    assert r.status_code == 201 and r.json()["event_id"], r.text
    return lead, r.json()


def _activity(client, env, lead):  # noqa: F811
    return [a["description"] for a in client.get(f"/api/v1/crm/leads/{lead['id']}/activity", headers=env["h"]).json()]


def test_anfitrion_que_repite_correo_ve_los_dos_eventos_con_una_cuenta(client, db, env, jobs):  # noqa: F811
    lead1, _ = _won(client, db, env, "repetido@example.com", "Camila")
    lead2, q2 = _won(client, db, env, "repetido@example.com", "Camila Dos", DAY_2)
    host = db.scalar(select(User).where(User.email == "repetido@example.com"))
    assert db.query(User).filter(User.email == "repetido@example.com").count() == 1
    assert db.scalar(select(HostInvite.id).where(HostInvite.user_id == host.id, HostInvite.lead_id == uuid.UUID(lead2["id"])))
    assert sum(j.get("template") == "acceso_anfitrion" for j in jobs) == 2  # se le avisa por el mismo canal
    from app.security import create_token
    mine = client.get("/api/v1/events", headers={"Authorization": f"Bearer {create_token(host)}"}).json()
    assert len(mine) == 2


@pytest.mark.parametrize("otro_salon", [False, True])
def test_correo_de_empleado_u_otro_salon_deja_nota_y_no_liga(client, db, env, jobs, make_user, otro_salon):  # noqa: F811
    tenant = None if otro_salon else db.get(Tenant, db.scalar(select(User.tenant_id).where(User.role == UserRole.ADMIN)))
    other, _ = make_user(role=UserRole.HOST if otro_salon else UserRole.SALES, tenant=tenant)
    lead, _ = _won(client, db, env, other.email, "Camila")
    assert lead["id"] and not db.scalar(select(HostInvite.id).where(HostInvite.lead_id == uuid.UUID(lead["id"])))
    assert db.get(Lead, uuid.UUID(lead["id"])).stage == LeadStage.WON
    assert any("correo" in d and "otro" in d for d in _activity(client, env, lead))
