"""Ronda 7, issue 114: detalles del centro de configuración de empresas (DEC 23/12/2026)."""
import pytest

from tests.test_company_config import P, _check, _config, company, owner  # noqa: F401


def _patch(client, owner, tid, **body):  # noqa: F811
    r = client.patch(f"{P}/tenants/{tid}/config", headers=owner, json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_un_recinto_sin_medidas_queda_pendiente_si_contrato_croquis(client, owner, company):  # noqa: F811
    tid = company(template="BODAS_GALAS")
    saved = _patch(client, owner, tid, locations=[{"name": "Jardín"}])
    check = _check(saved, "locations")
    assert (check["done"], check["detail"]) == (
        False, "Falta el largo y ancho de «Jardín» para el croquis: la empresa los captura en Recintos, desde su portal")

    two = _patch(client, owner, tid, locations=[{"name": "Terraza"}])
    assert _check(two, "locations")["detail"].startswith("Falta el largo y ancho de «Jardín» y 1 más para el croquis")

    without = _patch(client, owner, tid, plan={"modules": {"CROQUIS_2D": False}})
    assert _check(without, "locations")["done"]


def test_la_lista_escribe_en_singular_cuando_hay_uno(client, owner, company):  # noqa: F811
    tid = company(template="CORPORATIVO")
    one = _config(client, owner, tid)["catalog"][1:]
    saved = _patch(client, owner, tid, locations=[{"name": "Salón"}],
                   catalog=[{"id": i["id"], "archived": True} for i in one])
    saved = _patch(client, owner, tid, catalog=[{"id": saved["catalog"][0]["id"], "unit_price": "100", "available_in_quoter": True}])
    assert [_check(saved, s)["detail"] for s in ("plan", "locations", "catalog", "users")] == [
        "1 módulo además del núcleo", "1 recinto", "1 de 1 concepto listo para cotizar", "1 usuario"]


@pytest.mark.parametrize("name", ["a\x00b", "    "])
def test_editar_una_empresa_no_acepta_un_nombre_con_nul_ni_de_puros_espacios(client, owner, company, name):  # noqa: F811
    tid = company()
    assert client.patch(f"{P}/tenants/{tid}", headers=owner, json={"name": name}).status_code == 422
    assert _config(client, owner, tid)["company"]["name"] == "Hacienda Nueva"


def test_un_usuario_nuevo_no_acepta_un_nombre_con_nul(client, owner):  # noqa: F811
    r = client.post(f"{P}/tenants", headers=owner, json={
        "name": "Otra", "admin": {"email": "nul@empresa.example", "full_name": "a\x00b", "password": "segura1234"}})
    assert r.status_code == 422, r.text
