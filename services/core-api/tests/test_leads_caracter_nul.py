"""SRS §5 POST /crm/leads · PostgreSQL no guarda el carácter NUL: se rechaza con 422, no con 500 · issue #58."""
import pytest

from tests.test_leads import NEW_LEAD

URL = "/api/v1/crm/leads"


@pytest.mark.parametrize("field", ["first_name", "last_name", "next_action"])
def test_un_caracter_nul_da_422_al_crear_y_al_editar(client, make_user, field):
    _, h = make_user()
    assert client.post(URL, json={**NEW_LEAD, field: "Ana\x00x"}, headers=h).status_code == 422
    lead = client.post(URL, json=NEW_LEAD, headers=h).json()
    assert client.patch(f"{URL}/{lead['id']}", json={field: "Ana\x00x"}, headers=h).status_code == 422


def test_un_caracter_nul_en_la_ambientacion_da_422(client, make_user):
    _, h = make_user()
    r = client.post(URL, json={**NEW_LEAD, "ambiance_preferences": {"selected_decoration_ids": ["a\x00"]}}, headers=h)
    assert r.status_code == 422


def test_buscar_un_caracter_nul_no_encuentra_nada(client, make_user):
    _, h = make_user()
    client.post(URL, json=NEW_LEAD, headers=h)
    r = client.get(URL, params={"q": "\x00"}, headers=h)
    assert r.status_code == 422
