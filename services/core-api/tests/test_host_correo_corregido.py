"""P-43 · con el correo corregido, «Reenviar acceso» crea el acceso que no se pudo crear al ganar (issue #57; DEC #22)."""
import uuid

from sqlalchemy import select

from app.models import HostInvite, User, UserRole
from tests.test_commercial_flow import env  # noqa: F401
from tests.test_host_correo_repetido import _activity, _won, jobs  # noqa: F401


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
