"""Issue #76 · dos clientes con el mismo correo y otro teléfono: el vendedor confirma que es la misma persona (MrM, 23/12/2026)."""
import threading
import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.clock import DEFAULT_TIMEZONE, today_in
from app.main import app
from app.models import Lead, Module, Tenant, User, UserRole
from tests.test_commercial_flow import env  # noqa: F401
from tests.test_host_correo_repetido import DAY_2, _activate, _activity, _events_seen, _hosts, _won, jobs  # noqa: F401

DAY_3 = (today_in(DEFAULT_TIMEZONE) + timedelta(days=260)).isoformat()
EMAIL = "beto@example.com"
ANA, BETO = "+528112345601", "+528112345602"


def _link(jobs):  # noqa: F811
    return jobs[-1]["text"].split()[-1]


def _pending(client, env, lead):  # noqa: F811
    r = client.get(f"/api/v1/leads/{lead['id']}/host-access", headers=env["h"])
    assert r.status_code == 200, r.text
    return r.json()["same_person_as"]


def _confirm(client, env, lead, account_id, who="h"):  # noqa: F811
    return client.post(f"/api/v1/leads/{lead['id']}/host-access/same-person", json={"account_id": account_id}, headers=env[who])


def _open(client, link):
    return client.get(f"/api/v1/public/host-invites/{link.rsplit('/', 1)[1]}").status_code


@pytest.fixture
def ana_y_beto(client, db, env, jobs):  # noqa: F811
    """El lead de Ana se capturó con el correo de Beto y pagó; luego Beto contrata con su propio correo."""
    ana, q_ana = _won(client, db, env, EMAIL, "Ana", phone=ANA)
    link = _link(jobs)
    beto, q_beto = _won(client, db, env, EMAIL, "Beto", DAY_2, phone=BETO)
    return ana, q_ana, link, beto, q_beto


def test_el_enlace_de_ana_no_abre_el_evento_de_beto(client, db, env, jobs, ana_y_beto):  # noqa: F811
    ana, q_ana, link, beto, _ = ana_y_beto
    assert sum(j.get("template") == "acceso_anfitrion" for j in jobs) == 1  # a Beto no se le manda nada todavía
    _activate(client, link, EMAIL)
    assert _events_seen(client, db, EMAIL) == [q_ana["event_id"]]
    assert any("misma persona" in d for d in _activity(client, env, beto))
    assert _pending(client, env, ana) is None
    seen = _pending(client, env, beto)
    assert seen["name"] == "Ana" and ANA not in str(seen)


def test_al_confirmar_el_enlace_anterior_deja_de_servir(client, db, env, jobs, ana_y_beto):  # noqa: F811
    ana, q_ana, link, beto, q_beto = ana_y_beto
    r = _confirm(client, env, beto, _pending(client, env, beto)["account_id"])
    assert r.status_code == 200 and r.json() == {"sent": True}, r.text
    assert jobs[-1]["phone"] == BETO and _open(client, link) == 404 and _open(client, _link(jobs)) == 200
    _activate(client, _link(jobs), EMAIL)
    assert sorted(_events_seen(client, db, EMAIL)) == sorted([q_ana["event_id"], q_beto["event_id"]]) and _hosts(db) == [EMAIL]
    assert _pending(client, env, beto) is None


def test_despues_de_confirmar_el_acceso_se_reenvia_desde_el_segundo_lead(client, db, env, jobs, ana_y_beto):  # noqa: F811
    ana, _, _, beto, _ = ana_y_beto
    _confirm(client, env, beto, _pending(client, env, beto)["account_id"])
    first = _link(jobs)
    assert client.post(f"/api/v1/leads/{ana['id']}/host-access/resend", headers=env["h_admin"]).status_code == 409
    assert client.post(f"/api/v1/leads/{beto['id']}/host-access/resend", headers=env["h_admin"]).status_code == 200
    assert jobs[-1]["phone"] == BETO and _open(client, first) == 404 and _open(client, _link(jobs)) == 200


def test_con_la_cuenta_ya_activada_confirmar_solo_liga(client, db, env, jobs, ana_y_beto):  # noqa: F811
    _, q_ana, link, beto, q_beto = ana_y_beto
    _activate(client, link, EMAIL)
    assert _confirm(client, env, beto, _pending(client, env, beto)["account_id"]).status_code == 200
    assert _link(jobs).endswith("/anfitrion")  # entra con la contraseña que ya definió
    assert sorted(_events_seen(client, db, EMAIL)) == sorted([q_ana["event_id"], q_beto["event_id"]])


def test_si_no_es_la_misma_persona_se_corrige_el_correo_y_recibe_su_cuenta(client, db, env, jobs, ana_y_beto):  # noqa: F811
    _, _, link, beto, q_beto = ana_y_beto
    resend = f"/api/v1/leads/{beto['id']}/host-access/resend"
    r = client.post(resend, headers=env["h_admin"])
    assert r.status_code == 409 and "misma persona" in r.json()["detail"]
    assert client.patch(f"/api/v1/crm/leads/{beto['id']}", json={"email": "beto2@example.com"}, headers=env["h"]).status_code == 200
    assert _pending(client, env, beto) is None and client.post(resend, headers=env["h_admin"]).status_code == 200
    _activate(client, _link(jobs), "beto2@example.com")
    assert _events_seen(client, db, "beto2@example.com") == [q_beto["event_id"]] and _open(client, link) == 200


def test_solo_se_confirma_la_cuenta_que_se_vio_y_en_el_propio_salon(client, db, env, jobs, make_user, ana_y_beto):  # noqa: F811
    ana, _, _, beto, _ = ana_y_beto
    account = _pending(client, env, beto)["account_id"]
    assert _confirm(client, env, beto, str(uuid.uuid4())).status_code == 409
    assert _confirm(client, env, ana, account).status_code == 409
    _, other = make_user(role=UserRole.SALES)
    env["h_other"] = other
    assert _confirm(client, env, beto, account, "h_other").status_code == 404
    assert client.get(f"/api/v1/leads/{beto['id']}/host-access", headers=other).status_code == 404
    assert _pending(client, env, beto)["account_id"] == account


def test_si_no_sale_por_whatsapp_el_vendedor_no_recibe_el_enlace(client, db, env, jobs, ana_y_beto):  # noqa: F811
    _, _, _, beto, _ = ana_y_beto
    tenant = db.get(Tenant, db.scalar(select(User.tenant_id).where(User.email == EMAIL)))
    tenant.modules = [m for m in tenant.modules if m != Module.WHATSAPP_COMERCIAL]
    db.commit()
    assert _confirm(client, env, beto, _pending(client, env, beto)["account_id"]).json() == {"sent": False}


def test_dos_clientes_sin_telefono_no_cuentan_como_el_mismo(client, db, env, jobs, ana_y_beto):  # noqa: F811
    """El bot crea leads sin teléfono: que a los dos les falte no dice que sean la misma persona."""
    _, _, _, beto, _ = ana_y_beto
    db.query(Lead).filter(Lead.email == EMAIL).update({"phone": None})
    db.commit()
    assert _pending(client, env, beto)["name"] == "Ana"
    assert client.post(f"/api/v1/leads/{beto['id']}/host-access/resend", headers=env["h_admin"]).status_code == 409


def test_quien_ya_activo_su_propia_cuenta_no_se_confirma_en_otra(client, db, env, jobs):  # noqa: F811
    carla, q = _won(client, db, env, "carla@example.com", "Carla", phone=ANA)
    _activate(client, _link(jobs), "carla@example.com")
    _won(client, db, env, EMAIL, "Beto", DAY_2, phone=BETO)
    client.patch(f"/api/v1/crm/leads/{carla['id']}", json={"email": EMAIL}, headers=env["h"])
    assert _pending(client, env, carla) is None and _open(client, _link(jobs)) == 200
    assert _events_seen(client, db, "carla@example.com") == [q["event_id"]]


def test_al_confirmar_tambien_muere_el_enlace_de_su_cuenta_sin_activar(client, db, env, jobs):  # noqa: F811
    carla, _ = _won(client, db, env, "carla@example.com", "Carla", phone=ANA)
    own = _link(jobs)
    _won(client, db, env, EMAIL, "Beto", DAY_2, phone=BETO)
    client.patch(f"/api/v1/crm/leads/{carla['id']}", json={"email": EMAIL}, headers=env["h"])
    other = _link(jobs)
    assert _confirm(client, env, carla, _pending(client, env, carla)["account_id"]).status_code == 200
    assert [_open(client, x) for x in (own, other, _link(jobs))] == [404, 404, 200]
    # vuelve con su primer correo: esa cuenta nunca se activó y ya no tiene dueño, así que también se confirma y recibe un enlace que sirve
    again, _ = _won(client, db, env, "carla@example.com", "Carla", DAY_3, phone=ANA)
    assert _confirm(client, env, again, _pending(client, env, again)["account_id"]).status_code == 200
    assert _open(client, _link(jobs)) == 200


def test_la_cuenta_de_otro_salon_no_se_muestra(client, db, env, jobs, make_user):  # noqa: F811
    other, _ = make_user(role=UserRole.HOST)
    beto, _ = _won(client, db, env, other.email, "Beto", phone=BETO)
    assert _pending(client, env, beto) is None and _confirm(client, env, beto, str(other.id)).status_code == 409


def test_sin_evento_vigente_no_hay_nada_que_confirmar(client, db, env, jobs, ana_y_beto):  # noqa: F811
    _, _, _, beto, q_beto = ana_y_beto
    account = _pending(client, env, beto)["account_id"]
    assert client.post(f"/api/v1/events/{q_beto['event_id']}/cancel", json={"reason": "x"}, headers=env["h_admin"]).status_code == 200
    assert _pending(client, env, beto) is None and _confirm(client, env, beto, account).status_code == 409


def test_dos_confirmaciones_a_la_vez_mandan_un_solo_enlace(client, db, env, jobs, ana_y_beto):  # noqa: F811
    _, _, _, beto, _ = ana_y_beto
    account, got = _pending(client, env, beto)["account_id"], []
    db.commit()

    def click():
        with TestClient(app) as c:
            got.append(_confirm(c, env, beto, account).status_code)

    clicks = [threading.Thread(target=click) for _ in range(2)]
    for t in clicks:
        t.start()
    for t in clicks:
        t.join(20)
    assert sorted(got) == [200, 409] and _open(client, _link(jobs)) == 200
