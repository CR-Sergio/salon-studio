"""A04 · el anticipo de un apartado es el que congeló la propuesta, no el de las reglas de hoy · issue #75 · Operativo §3.1."""
from tests.test_commercial_flow import DAY, Q, env  # noqa: F401

RULES = "/api/v1/business-rules"


def _raise_deposit(client, h):
    rules = client.get(RULES, headers=h).json()
    rules.pop("updated_at")
    rules |= {"deposit_percentage": "50", "second_payment_percentage": "30", "final_payment_percentage": "20"}
    assert client.put(RULES, json=rules, headers=h).status_code == 200


def _hold(client, h):
    cal = client.get(f"/api/v1/calendar?month={DAY[:7]}", headers=h).json()
    [entry] = [e for loc in cal["locations"] for e in loc["entries"] if e["kind"] == "HOLD"]
    return entry


def test_el_apartado_pide_el_anticipo_de_la_propuesta_enviada(client, env):  # noqa: F811
    _, q = env["quotation"]("Ana")
    assert client.post(f"{Q}/{q['id']}/hold", headers=env["h"]).status_code == 200
    frozen = client.get(f"{Q}/{q['id']}", headers=env["h"]).json()["breakdown"]["payments"][0]
    _raise_deposit(client, env["h_admin"])
    hold = _hold(client, env["h"])
    assert (hold["deposit_required"], float(hold["deposit_percentage"])) == (frozen["amount"], float(frozen["percentage"]))


def test_en_borrador_siguen_mandando_las_reglas_vigentes(client, env):  # noqa: F811
    _, q = env["quotation"]("Ana", send=False)
    assert client.post(f"{Q}/{q['id']}/hold", headers=env["h"]).status_code == 200
    _raise_deposit(client, env["h_admin"])
    assert float(_hold(client, env["h"])["deposit_percentage"]) == 50
