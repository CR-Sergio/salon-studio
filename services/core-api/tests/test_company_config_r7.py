"""Ronda 7, issue 113 · DEC 23/12/2026 (un guardado entra todo o nada) · SRS §4 DECORATION_CATALOG."""
from tests.test_company_config import P, _config, company, owner  # noqa: F401


def _patch(client, owner, tid, **body):
    return client.patch(f"{P}/tenants/{tid}/config", headers=owner, json=body)


def test_quitar_un_concepto_libera_su_clave_para_otro_en_el_mismo_guardado(client, owner, company):  # noqa: F811
    tid = company(template="BODAS_GALAS")
    # el orden de los UPDATE sigue al id: se archiva el mayor para que el que toma su clave se escriba antes
    takes, leaves = sorted(_config(client, owner, tid)["catalog"][:2], key=lambda i: i["id"])
    r = _patch(client, owner, tid, catalog=[{"id": leaves["id"], "archived": True}, {"id": takes["id"], "sku": leaves["sku"]}])
    assert r.status_code == 200, r.text
    assert next(i for i in r.json()["catalog"] if i["id"] == takes["id"])["sku"] == leaves["sku"]


def test_el_choque_de_clave_o_correo_dice_que_renglon_es(client, owner, company):  # noqa: F811
    tid = company(template="BODAS_GALAS")
    config = _config(client, owner, tid)
    first, used = config["catalog"][:2]
    new = {"category": "BANQUETE", "item_name": "Repetido", "sku": used["sku"], "charge_unit": "POR_PIEZA", "unit_price": "1"}
    r = _patch(client, owner, tid, catalog=[{"id": first["id"], "item_name": "Otro nombre"}, new])
    assert r.status_code == 409, r.text
    assert (r.json().get("loc"), r.json().get("used_by")) == (["body", "catalog", 1, "sku"], used["item_name"])

    user = config["users"][0]
    dup = {"full_name": "Doble", "email": user["email"].upper(), "role": "SALES", "password": "ventas12345"}
    r = _patch(client, owner, tid, users=[{"id": user["id"], "full_name": "Otro"}, dup])
    assert r.status_code == 409, r.text
    assert r.json().get("loc") == ["body", "users", 1, "email"]
