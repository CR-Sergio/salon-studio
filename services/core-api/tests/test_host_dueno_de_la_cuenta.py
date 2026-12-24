"""P-43 · quién es dueño de una cuenta de anfitrión y a quién se le da un enlace con token · issues #52 y #80."""
import threading
import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import clock, hosts
from app.db import SessionLocal
from app.main import app
from app.models import HostInvite, Lead, User
from app.routers import quotations, whatsapp_portal
from tests.test_commercial_flow import env  # noqa: F401
from tests.test_host_correo_repetido import DAY_2, _again, _won, jobs  # noqa: F401
from tests.test_host_correo_corregido import _same_phone
from tests.test_host_reenviar_acceso_ligado import INVITE, _resend, _tokens


@pytest.mark.parametrize("dueno_activo", [False, True])
def test_una_liga_con_fecha_anterior_no_vuelve_dueno_al_lead_ligado(client, db, env, jobs, dueno_activo):  # noqa: F811
    """`created_at` es el inicio de la transacción: la de la liga pudo abrirse antes que la del dueño y guardarse después (#52)."""
    owner, _ = _won(client, db, env, "carrera@example.com", "Ana")
    linked, _ = _won(client, db, env, "carrera@example.com", "Otra", DAY_2)
    if dueno_activo:
        client.post(f"{INVITE}/{_tokens(jobs, owner)[0]}", json={"password": "contraseña-larga"})
    invite = lambda lead: db.scalar(select(HostInvite).where(HostInvite.lead_id == uuid.UUID(lead["id"])))  # noqa: E731
    invite(linked).created_at = invite(owner).created_at - timedelta(milliseconds=5)
    db.commit()

    assert _resend(client, env, linked).status_code == 409 and _tokens(jobs, linked) == []
    assert _resend(client, env, owner).status_code == (409 if dueno_activo else 200)


def test_reenviar_mientras_el_anfitrion_activa_no_deja_un_enlace_vivo(client, db, env, jobs):  # noqa: F811
    """El reenvío que llega a media activación no emite un enlace que le quitaría la cuenta (#80)."""
    lead, _ = _won(client, db, env, "alavez@example.com", "Ana")
    host_id = db.scalar(select(HostInvite.user_id).where(HostInvite.lead_id == uuid.UUID(lead["id"])))
    db.commit()
    got = {}

    def resend():
        with TestClient(app) as c:
            got["code"] = _resend(c, env, lead).status_code

    with SessionLocal() as activating:  # lo que hace use_invite, detenido antes de su commit
        user = activating.scalar(select(User).where(User.id == host_id).with_for_update())
        thread = threading.Thread(target=resend)
        thread.start()
        thread.join(timeout=1.5)
        user.session_version = 1
        for inv in activating.scalars(select(HostInvite).where(HostInvite.user_id == host_id)):
            inv.used_at = clock.now_utc()
        activating.commit()
    thread.join(timeout=10)

    assert got == {"code": 409}
    assert db.scalar(select(HostInvite.id).where(HostInvite.user_id == host_id, HostInvite.used_at.is_(None))) is None


def test_activar_espera_al_reenvio_y_el_enlace_anterior_ya_no_sirve(client, db, env, jobs):  # noqa: F811
    lead, _ = _won(client, db, env, "alreves@example.com", "Ana")
    [token] = _tokens(jobs, lead)
    host_id = db.scalar(select(HostInvite.user_id).where(HostInvite.lead_id == uuid.UUID(lead["id"])))
    db.commit()
    got = {}

    def activate():
        with TestClient(app) as c:
            got["code"] = c.post(f"{INVITE}/{token}", json={"password": "contraseña-larga"}).status_code

    with SessionLocal() as resending:  # el reenvío ya tiene la cuenta y todavía no invalida el enlace
        resending.scalar(select(User).where(User.id == host_id).with_for_update(key_share=True))
        thread = threading.Thread(target=activate)
        thread.start()
        thread.join(timeout=1.5)
        for inv in resending.scalars(select(HostInvite).where(HostInvite.user_id == host_id)):
            inv.used_at = clock.now_utc()
        resending.commit()
    thread.join(timeout=10)
    assert got == {"code": 404}


def test_dos_clientes_que_intercambian_correos_a_la_vez_no_se_bloquean(client, db, env, jobs, monkeypatch):  # noqa: F811
    ana, _ = _won(client, db, env, "a@example.com", "Ana")
    beto, _ = _won(client, db, env, "b@example.com", "Beto", DAY_2)
    _same_phone(db, ana, beto)
    for lead, email in ((ana, "b@example.com"), (beto, "a@example.com")):
        db.get(Lead, uuid.UUID(lead["id"])).email = email
    db.commit()
    both, real, got = threading.Barrier(2), hosts.owns_host_account, []

    def together(*args):  # las dos peticiones llegan a la mitad al mismo tiempo, si los candados lo dejan
        try:
            both.wait(timeout=2)
        except threading.BrokenBarrierError:
            pass
        return real(*args)

    def resend(lead):
        with TestClient(app, raise_server_exceptions=False) as c:
            got.append(_resend(c, env, lead).status_code)

    monkeypatch.setattr(hosts, "owns_host_account", together)
    threads = [threading.Thread(target=resend, args=(lead,)) for lead in (ana, beto)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(20)
    assert got == [200, 200]


def test_a_la_cuenta_que_cambia_de_correo_mientras_se_espera_no_se_liga_otro_cliente(client, db, env, jobs, monkeypatch):  # noqa: F811
    """A Ana se le corrige el correo justo cuando Beto, que compartía su cuenta por llevar el anterior, vuelve a contratar."""
    ana, _ = _won(client, db, env, "a@example.com", "Ana")
    beto, quote = _won(client, db, env, "a@example.com", "Beto", DAY_2)
    db.get(Lead, uuid.UUID(ana["id"])).email = "nuevo@example.com"
    db.commit()
    unlink, create, changing, threads = hosts._unlink_others, hosts.create_host_access, threading.Event(), []

    def slow_unlink(*args):
        unlink(*args)
        changing.set()
        threading.Event().wait(1.5)  # Beto llega y espera el candado

    def resend_ana():
        with TestClient(app) as c:
            _resend(c, env, ana)

    def after_ana_started(session, lead):
        threads.append(threading.Thread(target=resend_ana))
        threads[0].start()
        assert changing.wait(10)
        return create(session, lead)

    monkeypatch.setattr(hosts, "_unlink_others", slow_unlink)
    monkeypatch.setattr(quotations, "create_host_access", after_ana_started)
    _again(client, env, beto, quote)
    threads[0].join(15)
    db.expire_all()
    account = lambda lead: hosts.host_of(db, db.get(Lead, uuid.UUID(lead["id"]))).email  # noqa: E731
    assert (account(ana), account(beto)) == ("nuevo@example.com", "a@example.com")


def test_reenviar_a_los_dos_que_compartian_la_cuenta_no_se_bloquea(client, db, env, jobs, monkeypatch):  # noqa: F811
    """El reenvío de Ana anota en la bitácora de Beto mientras el de Beto espera la cuenta que Ana tiene."""
    ana, _ = _won(client, db, env, "a@example.com", "Ana")
    beto, _ = _won(client, db, env, "a@example.com", "Beto", DAY_2)
    db.get(Lead, uuid.UUID(ana["id"])).email = "nuevo@example.com"
    db.commit()
    unlink, owns, changing, beto_in, got = hosts._unlink_others, whatsapp_portal.owns_host_account, threading.Event(), threading.Event(), {}

    def unlink_after_beto(*args):
        changing.set()
        assert beto_in.wait(10)
        threading.Event().wait(0.5)  # Beto ya pidió la cuenta
        unlink(*args)

    def beto_arrives(session, lead, host):
        if str(lead.id) == beto["id"]:
            beto_in.set()
        return owns(session, lead, host)

    def resend(name, lead):
        with TestClient(app, raise_server_exceptions=False) as c:
            got[name] = _resend(c, env, lead).status_code

    monkeypatch.setattr(hosts, "_unlink_others", unlink_after_beto)
    monkeypatch.setattr(whatsapp_portal, "owns_host_account", beto_arrives)
    threads = [threading.Thread(target=resend, args=args) for args in (("ana", ana), ("beto", beto))]
    threads[0].start()
    assert changing.wait(10)
    threads[1].start()
    for t in threads:
        t.join(20)
    assert got["ana"] == 200 and got["beto"] in (200, 409)
