"""P-43 · «Reenviar acceso» en un lead ligado a la cuenta de otro lead no manda un enlace con token a su teléfono
· issue #49 · DEC 21/12/2026 (bucle, #22)."""
from tests.test_commercial_flow import env  # noqa: F401
from tests.test_host_correo_repetido import DAY_2, _won, jobs  # noqa: F401

EMAIL = "rep49@example.com"
INVITE = "/api/v1/public/host-invites"


def _tokens(jobs, lead):  # noqa: F811
    return [j["text"].split("/anfitrion/acceso/")[1] for j in jobs
            if j.get("template") == "acceso_anfitrion" and j["lead_id"] == lead["id"] and "/acceso/" in j["text"]]


def _resend(client, env, lead):  # noqa: F811
    return client.post(f"/api/v1/leads/{lead['id']}/host-access/resend", headers=env["h_admin"])


def test_reenviar_en_el_lead_ligado_no_emite_token_y_el_dueno_si(client, db, env, jobs):  # noqa: F811
    lead1, _ = _won(client, db, env, EMAIL, "Bea")
    lead2, _ = _won(client, db, env, EMAIL, "Otra Persona", DAY_2)
    tok1 = _tokens(jobs, lead1)[0]

    r = _resend(client, env, lead2)
    assert r.status_code == 409, r.text
    assert _tokens(jobs, lead2) == []
    assert client.get(f"{INVITE}/{tok1}").status_code == 200

    r = _resend(client, env, lead1)
    assert r.status_code == 200 and r.json()["sent"] is True, r.text
    nuevo = _tokens(jobs, lead1)[-1]
    assert nuevo != tok1 and client.get(f"{INVITE}/{tok1}").status_code == 404
    assert client.post(f"{INVITE}/{nuevo}", json={"password": "contraseña-larga"}).status_code == 200
