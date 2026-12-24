"""P-43 · con el correo corregido, «Reenviar acceso» crea el acceso que no se pudo crear al ganar (issue #57; DEC #22)."""
import threading
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models import HostInvite, Lead, Tenant, User, UserRole
from app.security import create_token
from tests.test_commercial_flow import env  # noqa: F401
from app.clock import DEFAULT_TIMEZONE, today_in
from tests.test_host_correo_repetido import DAY_2, _confirm, _won, jobs  # noqa: F401

DAY_3 = (today_in(DEFAULT_TIMEZONE) + timedelta(days=260)).isoformat()


def _same_phone(db, *leads):
    """Para la app son la misma persona: el mismo correo los liga sin preguntar (#22, #76)."""
    db.query(Lead).filter(Lead.id.in_([uuid.UUID(x["id"]) for x in leads])).update({"phone": "+528112345678"})
    db.commit()


def _resend(client, env, lead, h="h_admin"):  # noqa: F811
    return client.post(f"/api/v1/leads/{lead['id']}/host-access/resend", headers=env[h])


def _won_con_correo_ajeno(client, db, env, make_user):  # noqa: F811
    other, _ = make_user(role=UserRole.HOST)  # anfitrión de otro salón
    lead, _ = _won(client, db, env, other.email, "Camila")
    return lead, other


def test_con_el_correo_corregido_se_crea_y_se_manda_el_acceso(client, db, env, jobs, make_user):  # noqa: F811
    lead, _ = _won_con_correo_ajeno(client, db, env, make_user)
    assert client.patch(f"/api/v1/crm/leads/{lead['id']}", json={"email": "camila57@example.com"}, headers=env["h"]).status_code == 200
    r = _resend(client, env, lead)
    assert r.status_code == 200 and r.json()["sent"] is True, r.text
    host = db.scalar(select(User).where(User.email == "camila57@example.com"))
    assert host.role == UserRole.HOST and db.scalar(select(HostInvite.id).where(HostInvite.user_id == host.id, HostInvite.lead_id == uuid.UUID(lead["id"])))
    token = [j["text"] for j in jobs if j.get("template") == "acceso_anfitrion"][-1].split("/anfitrion/acceso/")[1]
    assert client.post(f"/api/v1/public/host-invites/{token}", json={"password": "contraseña-larga"}).status_code == 200
    assert _resend(client, env, lead).status_code == 409  # ya activó su cuenta


def test_si_el_correo_sigue_siendo_de_otro_dice_que_hacer(client, db, env, jobs, make_user):  # noqa: F811
    lead, other = _won_con_correo_ajeno(client, db, env, make_user)
    r = _resend(client, env, lead)
    assert r.status_code == 409 and "otro correo" in r.json()["detail"], r.text
    assert not [j for j in jobs if j.get("template") == "acceso_anfitrion"]
    assert db.scalar(select(HostInvite.id).where(HostInvite.lead_id == uuid.UUID(lead["id"]))) is None


def test_corregido_al_correo_de_un_anfitrion_del_salon_se_liga_sin_token(client, db, env, jobs, make_user):  # noqa: F811
    lead, _ = _won_con_correo_ajeno(client, db, env, make_user)
    same, _ = make_user(role=UserRole.HOST, tenant=db.get(Tenant, uuid.UUID(client.get("/api/v1/auth/me", headers=env["h"]).json()["tenant_id"])))
    same.session_version = 1  # ya la activó
    db.commit()
    h = {"Authorization": f"Bearer {create_token(same)}"}
    client.patch(f"/api/v1/crm/leads/{lead['id']}", json={"email": same.email}, headers=env["h"])
    r = _confirm(client, env, lead)
    assert r.status_code == 200, r.text
    assert "/acceso/" not in jobs[-1]["text"]  # un enlace con token le daría la cuenta a quien tenga el teléfono del lead (#49)
    assert len(client.get("/api/v1/events", headers=h).json()) == 1


def _invited(lead_id, db):
    return db.scalar(select(User).join(HostInvite, HostInvite.user_id == User.id).where(HostInvite.lead_id == uuid.UUID(lead_id))
                     .order_by(HostInvite.created_at.desc()).limit(1))


def test_corregir_el_correo_antes_de_activar_cambia_la_cuenta(client, db, env, jobs):  # noqa: F811
    lead, _ = _won(client, db, env, "mal@example.com", "Dora")
    client.patch(f"/api/v1/crm/leads/{lead['id']}", json={"email": "bien@example.com"}, headers=env["h"])
    assert _resend(client, env, lead).status_code == 200
    token = jobs[-1]["text"].split("/anfitrion/acceso/")[1]
    assert client.post(f"/api/v1/public/host-invites/{token}", json={"password": "contraseña-larga"}).json()["email"] == "bien@example.com"


@pytest.mark.parametrize("active", [True, False])
def test_un_lead_ligado_por_error_a_otra_cuenta_recibe_la_suya(client, db, env, jobs, active):  # noqa: F811
    first, _ = _won(client, db, env, "tres@example.com", "Ana")
    if active:
        token = jobs[-1]["text"].split("/anfitrion/acceso/")[1]
        client.post(f"/api/v1/public/host-invites/{token}", json={"password": "contraseña-larga"})
    lead, _ = _won(client, db, env, "tres@example.com", "Beto", DAY_2)
    assert _resend(client, env, lead).status_code == 409  # mientras lleve ese correo sigue ligado (#49)
    client.patch(f"/api/v1/crm/leads/{lead['id']}", json={"email": "beto@example.com"}, headers=env["h"])
    r = _resend(client, env, lead)
    assert r.status_code == 200, r.text
    ana, beto = _invited(first["id"], db), _invited(lead["id"], db)
    assert (ana.email, beto.email) == ("tres@example.com", "beto@example.com")
    seen = [client.get("/api/v1/events", headers={"Authorization": f"Bearer {create_token(u)}"}).json() for u in (ana, beto)]
    assert [len(s) for s in seen] == [1, 1] and seen[0] != seen[1]


def test_corregido_a_un_correo_ajeno_no_se_reenvia_al_anterior(client, db, env, jobs, make_user):  # noqa: F811
    other, _ = make_user(role=UserRole.HOST)
    lead, _ = _won(client, db, env, "dora@example.com", "Dora")
    sent = len(jobs)
    client.patch(f"/api/v1/crm/leads/{lead['id']}", json={"email": other.email}, headers=env["h"])
    r = _resend(client, env, lead)
    assert r.status_code == 409 and "otro correo" in r.json()["detail"] and len(jobs) == sent
    assert _invited(lead["id"], db).email == "dora@example.com"


def test_dos_clics_a_la_vez_crean_un_solo_acceso(client, db, env, jobs, make_user):  # noqa: F811
    lead, _ = _won_con_correo_ajeno(client, db, env, make_user)
    client.patch(f"/api/v1/crm/leads/{lead['id']}", json={"email": "clic@example.com"}, headers=env["h"])
    got = []
    clicks = [threading.Thread(target=lambda: got.append(_resend(client, env, lead).status_code)) for _ in range(4)]
    for t in clicks:
        t.start()
    for t in clicks:
        t.join()
    assert got == [200] * 4
    live = select(HostInvite).where(HostInvite.lead_id == uuid.UUID(lead["id"]), HostInvite.used_at.is_(None))
    assert len(db.scalars(live).all()) == 1 and db.query(User).filter(User.email == "clic@example.com").count() == 1


def test_al_corregir_el_correo_del_dueno_no_ve_el_evento_de_quien_se_ligo(client, db, env, jobs):  # noqa: F811
    ana, _ = _won(client, db, env, "beto@example.com", "Ana")  # el salón capturó el correo de Beto
    beto, _ = _won(client, db, env, "beto@example.com", "Beto", DAY_2)
    client.patch(f"/api/v1/crm/leads/{ana['id']}", json={"email": "ana@example.com"}, headers=env["h"])
    assert _resend(client, env, ana).status_code == 200
    account = _invited(ana["id"], db)
    seen = client.get("/api/v1/events", headers={"Authorization": f"Bearer {create_token(account)}"}).json()
    assert account.email == "ana@example.com" and len(seen) == 1
    assert any("Reenviar acceso" in a["description"] for a in client.get(f"/api/v1/crm/leads/{beto['id']}/activity", headers=env["h"]).json())
    assert _resend(client, env, beto).status_code == 200 and "/anfitrion/acceso/" in jobs[-1]["text"]
    assert _invited(beto["id"], db).email == "beto@example.com"


def test_corregir_y_regresar_el_correo_manda_un_enlace_que_sirve(client, db, env, jobs):  # noqa: F811
    ana, _ = _won(client, db, env, "a@example.com", "Ana")
    beto, _ = _won(client, db, env, "b@example.com", "Beto", DAY_2)
    _same_phone(db, ana, beto)
    for email in ("b@example.com", "a@example.com"):
        client.patch(f"/api/v1/crm/leads/{ana['id']}", json={"email": email}, headers=env["h"])
        assert _resend(client, env, ana).status_code == 200
    token = jobs[-1]["text"].split("/anfitrion/acceso/")[1]
    assert client.post(f"/api/v1/public/host-invites/{token}", json={"password": "contraseña-larga"}).json()["email"] == "a@example.com"


def test_dos_leads_con_el_mismo_correo_nuevo_a_la_vez(client, db, env, jobs):  # noqa: F811
    leads = [_won(client, db, env, f"{n}@example.com", n)[0] for n in ("uno",)] + [_won(client, db, env, "dos@example.com", "dos", DAY_2)[0]]
    _same_phone(db, *leads)
    for lead in leads:
        client.patch(f"/api/v1/crm/leads/{lead['id']}", json={"email": "juntos@example.com"}, headers=env["h"])
    got = []
    clicks = [threading.Thread(target=lambda x=lead: got.append(_resend(client, env, x).status_code)) for lead in leads]
    for t in clicks:
        t.start()
    for t in clicks:
        t.join()
    assert got == [200, 200] and db.query(User).filter(User.email == "juntos@example.com").count() == 1


def test_corregido_a_una_cuenta_que_ya_tenia_no_conserva_la_del_otro(client, db, env, jobs):  # noqa: F811
    ana, _ = _won(client, db, env, "ana@example.com", "Ana")
    token = jobs[-1]["text"].split("/anfitrion/acceso/")[1]
    client.post(f"/api/v1/public/host-invites/{token}", json={"password": "contraseña-larga"})
    again, _ = _won(client, db, env, "beto@example.com", "Ana", DAY_2)  # su segundo evento, con el correo de Beto
    wrong = jobs[-1]["text"].split("/anfitrion/acceso/")[1]
    beto, _ = _won(client, db, env, "beto@example.com", "Beto", DAY_3)
    _same_phone(db, ana, again)
    client.patch(f"/api/v1/crm/leads/{again['id']}", json={"email": "ana@example.com"}, headers=env["h"])
    assert _resend(client, env, again).status_code == 200
    assert client.post(f"/api/v1/public/host-invites/{wrong}", json={"password": "contraseña-larga"}).status_code == 404
    assert _resend(client, env, beto).status_code == 200 and "/anfitrion/acceso/" in jobs[-1]["text"]
    seen = [client.get("/api/v1/events", headers={"Authorization": f"Bearer {create_token(_invited(x['id'], db))}"}).json() for x in (again, beto)]
    assert [len(x) for x in seen] == [2, 1]


def test_el_correo_repetido_de_un_solo_lead_no_da_enlace_a_una_cuenta_activa(client, db, env, jobs):  # noqa: F811
    ana, _ = _won(client, db, env, "a@example.com", "Ana")
    token = jobs[-1]["text"].split("/anfitrion/acceso/")[1]
    beto, _ = _won(client, db, env, "b@example.com", "Beto", DAY_2)
    _same_phone(db, ana, beto)
    client.patch(f"/api/v1/crm/leads/{ana['id']}", json={"email": "b@example.com"}, headers=env["h"])
    assert _resend(client, env, ana).status_code == 200
    db.query(User).filter(User.email == "a@example.com").update({"session_version": 1})  # ya la había activado
    db.commit()
    client.patch(f"/api/v1/crm/leads/{ana['id']}", json={"email": "a@example.com"}, headers=env["h"])
    assert _resend(client, env, ana).status_code == 200
    assert "/acceso/" not in jobs[-1]["text"] and token
