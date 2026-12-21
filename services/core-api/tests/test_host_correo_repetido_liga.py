"""P-43 · cliente que repite con el mismo correo: la liga nunca manda un enlace con token al teléfono del lead nuevo
· issue #22 · DEC 21/12/2026 (bucle)."""
import pytest

from app.models import User
from app.security import create_token
from tests.test_commercial_flow import env  # noqa: F401
from tests.test_host_correo_repetido import DAY_2, _won, jobs  # noqa: F401

EMAIL = "rep3@example.com"
INVITE = "/api/v1/public/host-invites"


def _aviso(jobs, lead):  # noqa: F811
    return [j for j in jobs if j.get("template") == "acceso_anfitrion" and j["lead_id"] == lead["id"]]


@pytest.mark.parametrize("activa_antes", [False, True])
def test_el_lead_nuevo_se_liga_sin_enlace_con_token(client, db, env, jobs, activa_antes):  # noqa: F811
    lead1, _ = _won(client, db, env, EMAIL, "Bea")
    tok1 = _aviso(jobs, lead1)[0]["text"].split("/anfitrion/acceso/")[1]
    if activa_antes:
        assert client.post(f"{INVITE}/{tok1}", json={"password": "contraseña-larga"}).status_code == 200

    lead2, _ = _won(client, db, env, EMAIL, "Otra Persona", DAY_2)
    aviso = _aviso(jobs, lead2)
    assert len(aviso) == 1 and aviso[0]["text"].endswith("/anfitrion") and "/acceso/" not in aviso[0]["text"]

    if not activa_antes:  # el enlace del lead 1 sigue sirviendo: es su dueño quien define la contraseña
        assert client.get(f"{INVITE}/{tok1}").status_code == 200
        assert client.post(f"{INVITE}/{tok1}", json={"password": "contraseña-larga"}).status_code == 200
    db.expire_all()
    host = db.query(User).filter(User.email == EMAIL).one()
    mine = client.get("/api/v1/events", headers={"Authorization": f"Bearer {create_token(host)}"}).json()
    assert len(mine) == 2
