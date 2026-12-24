"""P-43 · un cliente que repite con el mismo correo · issue #22 · DEC 21/12/2026 (bucle)."""
import hashlib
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


def _won(client, db, env, email, name, day=None, phone=None):  # noqa: F811
    """El mismo correo lleva el mismo teléfono (el cliente que repite, #22), salvo que se diga otro (#76)."""
    lead, q = env["quotation"](name, *([day] if day else []))
    db.query(Lead).filter(Lead.id == uuid.UUID(lead["id"])).update(
        {"email": email, **({"phone": phone or f"+5281{int(hashlib.sha256(email.encode()).hexdigest(), 16) % 10**8:08d}"} if email else {})})
    db.commit()
    client.post(f"{Q}/{q['id']}/accept", headers=env["h"])
    r = client.post(f"{Q}/{q['id']}/payments", json={"kind": "DEPOSIT", "amount": "34800"}, headers=env["h"])
    assert r.status_code == 201 and r.json()["event_id"], r.text
    return lead, r.json()


def _confirm(client, env, lead):  # noqa: F811
    """El vendedor confirma en la ficha que es la misma persona (#76)."""
    url = f"/api/v1/leads/{lead['id']}/host-access"
    account = client.get(url, headers=env["h"]).json()["same_person_as"]
    return client.post(f"{url}/same-person", json={"account_id": account["account_id"]}, headers=env["h"])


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


def _again(client, env, lead, q, **patch):  # noqa: F811
    """Cancela, corrige el correo si viene, y aparta otra vez."""
    assert client.post(f"/api/v1/events/{q['event_id']}/cancel", json={"reason": "x"}, headers=env["h_admin"]).status_code == 200
    if patch:
        assert client.patch(f"/api/v1/crm/leads/{lead['id']}", json=patch, headers=env["h"]).status_code == 200
    q2 = client.post(Q, json={"lead_id": lead["id"]}, headers=env["h"]).json()
    client.patch(f"{Q}/{q2['id']}", json={"event_date": DAY_2, "location_id": q["location_id"], "guest_count": 100}, headers=env["h"])
    client.post(f"{Q}/{q2['id']}/items", json={"catalog_item_id": q["items"][0]["catalog_item_id"], "quantity": 1}, headers=env["h"])
    client.post(f"{Q}/{q2['id']}/send", headers=env["h"])
    total = client.post(f"{Q}/{q2['id']}/accept", headers=env["h"]).json()["total"]
    r = client.post(f"{Q}/{q2['id']}/payments", json={"kind": "DEPOSIT", "amount": total}, headers=env["h"]).json()
    assert r["event_id"] and r["event_id"] != q["event_id"]
    return r


def _activate(client, link, email):
    r = client.post(f"/api/v1/public/host-invites/{link.rsplit('/', 1)[1]}", json={"email": email, "password": "contraseña-larga"})
    assert r.status_code == 200, r.text


def _hosts(db):
    db.expire_all()
    return sorted(db.scalars(select(User.email).where(User.role == UserRole.HOST)))


@pytest.mark.parametrize("activated", [True, False])
def test_quien_cancela_y_vuelve_a_contratar_conserva_su_cuenta(client, db, env, jobs, activated):  # noqa: F811
    """El lead no dio correo: activa su panel con el suyo (o nunca lo abre), cancela y aparta otra fecha (P-42, P-43)."""
    lead, q = _won(client, db, env, None, "Lucía")
    link = jobs[-1]["text"].split()[-1]
    if activated:
        _activate(client, link, "lucia@correo.example")
    _again(client, env, lead, q)
    assert len(_hosts(db)) == 1
    new_link = jobs[-1]["text"].split()[-1]
    assert new_link.endswith("/anfitrion") if activated else ("/anfitrion/acceso/" in new_link and new_link != link)


def test_un_lead_ligado_a_otra_cuenta_nunca_recibe_su_token(client, db, env, jobs):  # noqa: F811
    _won(client, db, env, "repetido@example.com", "Camila")  # sin activar
    lead, q = _won(client, db, env, "repetido@example.com", "Camila Dos", DAY_2)
    _again(client, env, lead, q)
    assert jobs[-1]["text"].split()[-1].endswith("/anfitrion") and _hosts(db) == ["repetido@example.com"]


def _events_seen(client, db, email):
    from app.security import create_token
    user = db.scalar(select(User).where(User.email == email))
    return [e["id"] for e in client.get("/api/v1/events", headers={"Authorization": f"Bearer {create_token(user)}"}).json()]


@pytest.mark.parametrize("new_email", ["nuevo", "otro anfitrión", "empleado"])
def test_con_el_correo_corregido_el_dueno_anterior_deja_de_ver_sus_eventos(client, db, env, jobs, make_user, new_email):  # noqa: F811
    tenant = db.get(Tenant, db.scalar(select(User.tenant_id).where(User.role == UserRole.ADMIN)))
    _, ana = _won(client, db, env, "ana@example.com", "Ana")
    _activate(client, jobs[-1]["text"].split()[-1], "ana@example.com")
    lead, q = _won(client, db, env, "ana@example.com", "Beto", DAY_2)  # capturado con el correo de Ana
    email = {"nuevo": lambda: "beto@example.com", "otro anfitrión": lambda: make_user(role=UserRole.HOST, tenant=tenant)[0].email,
             "empleado": lambda: make_user(role=UserRole.SALES, tenant=tenant)[0].email}[new_email]()
    r = _again(client, env, lead, q, email=email)
    assert _events_seen(client, db, "ana@example.com") == [ana["event_id"]]
    if new_email == "nuevo":
        assert "/anfitrion/acceso/" in jobs[-1]["text"]
    if new_email == "otro anfitrión":
        assert _confirm(client, env, lead).status_code == 200
        assert r["event_id"] in _events_seen(client, db, email)


def test_quien_ya_activo_su_cuenta_la_conserva_aunque_cambie_su_correo_en_el_lead(client, db, env, jobs):  # noqa: F811
    lead, q = _won(client, db, env, "ana@example.com", "Ana")
    _activate(client, jobs[-1]["text"].split()[-1], "ana@example.com")
    _again(client, env, lead, q, email="ana.nueva@example.com")
    assert jobs[-1]["text"].split()[-1].endswith("/anfitrion") and _hosts(db) == ["ana@example.com"]


def test_el_enlace_nuevo_lleva_el_correo_corregido(client, db, env, jobs):  # noqa: F811
    lead, q = _won(client, db, env, "tresmal@example.com", "Tres")
    _again(client, env, lead, q, email="tresbien@example.com")
    assert "/anfitrion/acceso/" in jobs[-1]["text"] and _hosts(db) == ["tresbien@example.com"]


def test_quien_no_activo_y_cambia_al_correo_de_otro_anfitrion_queda_en_esa_cuenta(client, db, env, jobs, make_user):  # noqa: F811
    tenant = db.get(Tenant, db.scalar(select(User.tenant_id).where(User.role == UserRole.ADMIN)))
    carla = make_user(role=UserRole.HOST, tenant=tenant)[0].email
    lead, q = _won(client, db, env, "ana@example.com", "Ana")  # nunca abre su enlace
    r = _again(client, env, lead, q, email=carla)
    assert _confirm(client, env, lead).status_code == 200
    assert r["event_id"] in _events_seen(client, db, carla)
