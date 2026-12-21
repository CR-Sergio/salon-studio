"""P-43 «Reenviar acceso»: el enlace del anfitrión va al contacto de la conversación, no al teléfono editado del lead (#48)."""
from tests.test_sprint10 import PHONE, _conversation, _sent_quotation, env  # noqa: F401  (fixture)

OTRO_CLIENTE = "+525510000309"


def test_acceso_del_anfitrion_va_al_contacto_de_la_conversacion(client, env, db):
    lead, q = _sent_quotation(client, env)
    _conversation(db, env, lead["lead_id"])
    client.post(f"/api/v1/quotations/{q['id']}/accept", headers=env["h"])
    client.post(f"/api/v1/quotations/{q['id']}/payments", json={"kind": "DEPOSIT", "amount": q["breakdown"]["payments"][0]["amount"]},
                headers=env["h"])
    assert client.patch(f"/api/v1/crm/leads/{lead['lead_id']}", json={"phone": OTRO_CLIENTE}, headers=env["h"]).status_code == 200
    assert client.post(f"/api/v1/leads/{lead['lead_id']}/host-access/resend", headers=env["h"]).json()["sent"] is True
    assert [j["phone"] for j in env["jobs"] if j.get("template") == "acceso_anfitrion"] == [PHONE, PHONE]
