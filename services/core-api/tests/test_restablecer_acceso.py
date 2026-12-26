"""P-43 · «Restablecer acceso» del anfitrión que olvidó su contraseña o cuyo acceso le llegó a otra persona · #140 (MrM 26/12/2026)."""
import threading
import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app import clock
from app.models import Event, EventStatus, HostInvite, Lead, Tenant, User, UserRole, WaChannel, WaContact
from app.routers import whatsapp_portal
from tests.test_commercial_flow import env  # noqa: F401
from tests.test_host_correo_repetido import DAY_2, _confirm, _won, jobs  # noqa: F401

NATIVE = {"X-Client-Type": "native"}
PASSWORD, NEW = "contraseña-larga", "otra-contraseña"


def _url(lead):
    return f"/api/v1/leads/{lead['id']}/host-access/reset"


def _preview(client, env, lead):  # noqa: F811
    r = client.get(_url(lead), headers=env["h_admin"])
    assert r.status_code == 200, r.text
    return r.json()["reset"]


def _reset(client, env, lead, h="h_admin", **other):  # noqa: F811
    seen = {k: v for k, v in _preview(client, env, lead).items() if k in ("account_id", "email", "phone")}
    return client.post(_url(lead), json={**seen, **other}, headers=env[h])


def _token(jobs):  # noqa: F811
    return jobs[-1]["text"].split("/anfitrion/acceso/")[1]


def _open(client, token, password=PASSWORD, **body):
    return client.post(f"/api/v1/public/host-invites/{token}", json={"password": password, **body})


def _login(client, email, password=PASSWORD):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password}, headers=NATIVE)


def _events(client, email, password):
    r = _login(client, email, password)
    assert r.status_code == 200, r.text
    return {e["id"] for e in client.get("/api/v1/events", headers={"Authorization": f"Bearer {r.json()['access_token']}"}).json()}


def _edit(client, env, lead, **data):  # noqa: F811
    assert client.patch(f"/api/v1/crm/leads/{lead['id']}", json=data, headers=env["h"]).status_code == 200


@pytest.fixture
def ana(client, db, env, jobs):  # noqa: F811
    lead, q = _won(client, db, env, "ana@example.com", "Ana")
    assert _open(client, _token(jobs)).status_code == 200
    return lead, q


def test_quien_olvido_su_contrasena_recibe_un_enlace_y_la_anterior_se_cierra(client, env, jobs, ana):  # noqa: F811
    lead, q = ana
    old = {"Authorization": f"Bearer {_login(client, 'ana@example.com').json()['access_token']}"}
    seen = _preview(client, env, lead)
    assert seen["email"] == seen["account_email"] == "ana@example.com" and seen["phone"].startswith("+5281") and seen["others"] == []
    r = _reset(client, env, lead)
    assert r.status_code == 200 and r.json() == {"sent": True, "url": None, "outcome": "LINK"}, r.text
    assert jobs[-1]["phone"] == seen["phone"] and "contraseña" in jobs[-1]["text"]
    assert client.get("/api/v1/events", headers=old).status_code == 401
    assert _login(client, "ana@example.com").status_code == 401
    token = _token(jobs)
    assert _open(client, token, NEW).json()["email"] == "ana@example.com"
    assert client.get("/api/v1/events", headers=old).status_code == 401  # definir la nueva no revive la sesión anterior
    assert _open(client, token).status_code == 404
    assert _events(client, "ana@example.com", NEW) == {q["event_id"]}
    done = [a for a in client.get(f"/api/v1/crm/leads/{lead['id']}/activity", headers=env["h"]).json() if "Restableció" in a["description"]]
    assert len(done) == 1 and token not in str(done)


def test_restablecer_otra_vez_invalida_el_enlace_anterior(client, env, jobs, ana):  # noqa: F811
    _reset(client, env, ana[0])
    first = _token(jobs)
    assert _reset(client, env, ana[0]).status_code == 200
    assert _open(client, first).status_code == 404 and _open(client, _token(jobs)).status_code == 200


def test_el_acceso_que_le_llego_a_otra_persona_pasa_al_cliente(client, env, jobs, ana):  # noqa: F811
    lead, q = ana
    _edit(client, env, lead, email="ana.real@example.com", phone="+528112340140")
    seen = _preview(client, env, lead)
    assert (seen["account_email"], seen["email"], seen["phone"]) == ("ana@example.com", "ana.real@example.com", "+528112340140")
    assert _reset(client, env, lead).status_code == 200
    assert jobs[-1]["phone"] == "+528112340140"  # el de la ficha, que es el que Gerencia confirmó
    assert _open(client, _token(jobs), NEW).json()["email"] == "ana.real@example.com"
    assert _login(client, "ana@example.com").status_code == 401
    assert _events(client, "ana.real@example.com", NEW) == {q["event_id"]}


def _wrote(db, lead_id):
    """Quien recibió el acceso por error ya escribió por WhatsApp: su conversación sigue en la ficha aunque le corrijan el teléfono."""
    lead = db.get(Lead, uuid.UUID(lead_id))
    channel = WaChannel(tenant_id=lead.tenant_id, provider="SIMULATOR", phone_number_id=f"sim-{uuid.uuid4().hex[:8]}", enabled=True)
    db.add(channel)
    db.flush()
    db.add(WaContact(tenant_id=lead.tenant_id, channel_id=channel.id, phone=lead.phone, lead_id=lead.id, last_inbound_at=clock.now_utc()))
    db.commit()


def test_va_al_telefono_de_la_ficha_aunque_la_conversacion_sea_de_otro(client, db, env, jobs, ana):  # noqa: F811
    _wrote(db, ana[0]["id"])
    _edit(client, env, ana[0], phone="+528112340140")
    assert _reset(client, env, ana[0]).status_code == 200
    assert jobs[-1]["phone"] == _preview(client, env, ana[0])["phone"] == "+528112340140"


@pytest.mark.parametrize("then", ["corrige el correo y reenvía", "confirma que es la misma persona"])
def test_lo_que_sigue_al_restablecer_tampoco_va_a_la_persona_equivocada(client, db, env, jobs, ana, then):  # noqa: F811
    _wrote(db, ana[0]["id"])
    _won(client, db, env, "carla@example.com", "Carla", DAY_2)  # sin activar
    _edit(client, env, ana[0], email="carla@example.com", phone="+528112340140")
    assert _reset(client, env, ana[0]).json()["outcome"] == "CONFIRM"
    if then.startswith("corrige"):
        _edit(client, env, ana[0], email="ana.real@example.com")
        assert client.post(f"/api/v1/leads/{ana[0]['id']}/host-access/resend", headers=env["h_admin"]).status_code == 200
    else:
        assert _confirm(client, env, ana[0]).status_code == 200
    assert "/anfitrion/acceso/" in jobs[-1]["text"] and jobs[-1]["phone"] == "+528112340140"


@pytest.mark.parametrize("ended", [EventStatus.CLOSED, EventStatus.CANCELLED])
def test_quien_repite_restablece_desde_su_evento_vigente(client, db, env, jobs, ana, ended):  # noqa: F811
    second, q2 = _won(client, db, env, "ana@example.com", "Ana", DAY_2)
    db.query(Event).filter(Event.id == uuid.UUID(ana[1]["event_id"])).update(
        {"status": ended, **({"cancelled_at": clock.now_utc()} if ended == EventStatus.CANCELLED
                             else {"closed_at": clock.now_utc(), "closure_json": {}, "survey_due_at": clock.now_utc()})})
    db.commit()
    assert _preview(client, env, ana[0]) is None
    assert _reset(client, env, second).status_code == 200
    assert _open(client, _token(jobs), NEW).status_code == 200
    assert q2["event_id"] in _events(client, "ana@example.com", NEW)
    assert _login(client, "ana@example.com").status_code == 401


def test_confirmar_la_misma_persona_en_otra_ficha_no_mata_el_enlace(client, db, env, jobs, ana):  # noqa: F811
    _reset(client, env, ana[0])
    token = _token(jobs)
    other, _ = _won(client, db, env, "ana@example.com", "Ana", DAY_2, phone="+528112340141")
    assert _confirm(client, env, other).status_code == 200
    assert "/anfitrion/acceso/" not in jobs[-1]["text"]
    notes = str(client.get(f"/api/v1/crm/leads/{other['id']}/activity", headers=env["h"]).json())
    assert "Confirmó que es la misma persona" in notes and "ya no sirven" not in notes
    assert _open(client, token, NEW).status_code == 200


def test_dos_restablecer_a_la_vez_dejan_un_solo_enlace(client, db, env, jobs, ana):  # noqa: F811
    seen = {k: v for k, v in _preview(client, env, ana[0]).items() if k in ("account_id", "email", "phone")}
    got = []
    clicks = [threading.Thread(target=lambda: got.append(client.post(_url(ana[0]), json=seen, headers=env["h_admin"]).status_code)) for _ in range(4)]
    for t in clicks:
        t.start()
    for t in clicks:
        t.join()
    assert got == [200] * 4 and db.query(HostInvite).filter(HostInvite.used_at.is_(None)).count() == 1


def test_quien_agoto_sus_intentos_entra_con_la_nueva(client, env, jobs, ana):  # noqa: F811
    codes = [_login(client, "ana@example.com", "no-me-acuerdo").status_code for _ in range(11)]
    assert codes[-1] == 429
    _reset(client, env, ana[0])
    _open(client, _token(jobs), NEW)
    assert _login(client, "ana@example.com", NEW).status_code == 200


def test_un_enlace_sin_usar_del_correo_equivocado_muere_al_ligar_el_evento(client, db, env, jobs, ana):  # noqa: F811
    phone = db.get(Lead, uuid.UUID(ana[0]["id"])).phone
    second, _ = _won(client, db, env, "mal@example.com", "Ana", DAY_2, phone=phone)
    wrong = _token(jobs)
    _edit(client, env, second, email="ana@example.com")
    assert client.post(f"/api/v1/leads/{second['id']}/host-access/resend", headers=env["h_admin"]).status_code == 200
    assert _open(client, wrong).status_code == 404


def test_la_cuenta_que_tambien_es_de_otro_cliente_sigue_siendo_suya(client, db, env, jobs, ana):  # noqa: F811
    lead, q = ana  # la ficha de Ana llevaba el correo de Beto y Beto activó la cuenta
    beto, q2 = _won(client, db, env, "ana@example.com", "Beto", DAY_2)
    assert [o["name"] for o in _preview(client, env, lead)["others"]] == ["Beto"]
    _edit(client, env, lead, email="ana.real@example.com", phone="+528112340140")
    assert _reset(client, env, lead).status_code == 200
    assert _open(client, _token(jobs), NEW).status_code == 200
    assert _events(client, "ana.real@example.com", NEW) == {q["event_id"]}
    assert _events(client, "ana@example.com", PASSWORD) == {q2["event_id"]}
    notes = str([a["description"] for a in client.get(f"/api/v1/crm/leads/{lead['id']}/activity", headers=env["h"]).json()])
    assert "este evento salió de la cuenta ana@example.com" in notes and "ya no sirven" not in notes.split("Restableció")[1].split("'")[0]
    assert _reset(client, env, beto).status_code == 200  # ahora la cuenta es de Beto


def test_si_el_correo_corregido_es_de_otro_cliente_se_cierra_y_se_pide_confirmar(client, db, env, jobs, ana):  # noqa: F811
    lead, q = ana
    _won(client, db, env, "carla@example.com", "Carla", DAY_2)
    assert _open(client, _token(jobs)).status_code == 200
    sent = len(jobs)
    _edit(client, env, lead, email="carla@example.com")
    assert _reset(client, env, lead).json() == {"sent": False, "url": None, "outcome": "CONFIRM"}
    assert len(jobs) == sent and _login(client, "ana@example.com").status_code == 401
    assert q["event_id"] not in _events(client, "carla@example.com", PASSWORD)
    assert _confirm(client, env, lead).status_code == 200
    assert q["event_id"] in _events(client, "carla@example.com", PASSWORD)


def test_el_correo_que_quedo_libre_sirve_para_su_dueno(client, db, env, jobs, ana):  # noqa: F811
    _won(client, db, env, "carla@example.com", "Carla", DAY_2)
    _edit(client, env, ana[0], email="carla@example.com")
    assert _reset(client, env, ana[0]).status_code == 200
    _edit(client, env, ana[0], email="ana@example.com")
    assert client.post(f"/api/v1/leads/{ana[0]['id']}/host-access/resend", headers=env["h_admin"]).status_code == 200
    assert _open(client, _token(jobs), NEW).json()["email"] == "ana@example.com"


@pytest.mark.parametrize("whose", ["empleado", "anfitrión de otro salón"])
def test_el_correo_corregido_de_otro_usuario_no_cambia_nada(client, db, env, jobs, make_user, ana, whose):  # noqa: F811
    tenant = db.get(Tenant, db.scalar(select(User.tenant_id).where(User.role == UserRole.ADMIN)))
    other = make_user(role=UserRole.SALES, tenant=tenant) if whose == "empleado" else make_user(role=UserRole.HOST)
    _edit(client, env, ana[0], email=other[0].email)
    r = _reset(client, env, ana[0])
    assert r.status_code == 409 and "otro correo" in r.json()["detail"]
    assert _login(client, "ana@example.com").status_code == 200


def test_un_evento_ligado_no_restablece_la_cuenta_de_otro_cliente(client, db, env, jobs, ana):  # noqa: F811
    seen = _preview(client, env, ana[0])
    linked, _ = _won(client, db, env, "ana@example.com", "Otra Persona", DAY_2)
    _edit(client, env, linked, phone="+528112340142")
    sent = len(jobs)
    assert _preview(client, env, linked) is None
    r = client.post(_url(linked), json={k: seen[k] for k in ("account_id", "email", "phone")}, headers=env["h_admin"])
    assert r.status_code == 409 and len(jobs) == sent and _login(client, "ana@example.com").status_code == 200


@pytest.mark.parametrize("changed", [{"phone": "+528100000000"}, {"email": "otro@example.com"}, {"account_id": str(uuid.uuid4())}])
def test_si_los_datos_cambiaron_mientras_se_confirmaba_no_se_manda(client, env, jobs, ana, changed):  # noqa: F811
    sent = len(jobs)
    r = _reset(client, env, ana[0], **changed)
    assert r.status_code == 409 and len(jobs) == sent and _login(client, "ana@example.com").status_code == 200


def test_solo_gerencia_del_mismo_salon(client, env, jobs, make_user, ana):  # noqa: F811
    assert client.get(_url(ana[0]), headers=env["h"]).status_code == 403
    assert _reset(client, env, ana[0], h="h").status_code == 403
    env["h_otro"] = make_user(role=UserRole.ADMIN)[1]
    assert client.get(_url(ana[0]), headers=env["h_otro"]).status_code == 404
    assert _reset(client, env, ana[0], h="h_otro").status_code == 404


def test_quien_no_ha_activado_usa_reenviar_acceso(client, db, env, jobs):  # noqa: F811
    lead, _ = _won(client, db, env, "nueva@example.com", "Nueva")
    assert _preview(client, env, lead) is None


def test_si_no_sale_por_whatsapp_se_da_el_enlace_para_copiar(client, env, jobs, ana, monkeypatch):  # noqa: F811
    def down(*a, **k):
        raise HTTPException(502, "caído")

    monkeypatch.setattr(whatsapp_portal, "send_job", down)
    r = _reset(client, env, ana[0]).json()
    assert r["sent"] is False and _open(client, r["url"].rsplit("/", 1)[1], NEW).status_code == 200


def test_sin_telefono_en_la_ficha_solo_se_copia(client, db, env, jobs, ana):  # noqa: F811
    db.query(Lead).filter(Lead.id == uuid.UUID(ana[0]["id"])).update({"phone": None})
    db.commit()
    sent = len(jobs)
    r = _reset(client, env, ana[0]).json()
    assert r["sent"] is False and "/anfitrion/acceso/" in r["url"] and len(jobs) == sent
    assert "la ficha no tiene teléfono" in str(client.get(f"/api/v1/crm/leads/{ana[0]['id']}/activity", headers=env["h"]).json())
    assert db.query(HostInvite).filter(HostInvite.used_at.is_(None)).count() == 1
