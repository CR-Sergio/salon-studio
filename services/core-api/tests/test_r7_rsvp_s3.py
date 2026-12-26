"""Issue #119 · DECISIONES Q25: la confirmación se guarda aunque el pase no salga, también con el almacén de imágenes caído."""
import pytest

from app import storage
from app.models import Guest, RsvpStatus
from tests.test_sprint11 import LOPEZ, env, send_all, setup_guests, tap, without_pass  # noqa: F401


@pytest.fixture
def s3_down(monkeypatch):
    def fail(*args, **kwargs):
        raise ConnectionError("S3 caído")

    monkeypatch.setattr(storage, "put", fail)


def test_el_toque_con_s3_caido_confirma_y_no_promete_el_pase(client, env, db, s3_down):
    setup_guests(client, env)
    inv = send_all(client, env, db)[LOPEZ]
    r = tap(client, env, LOPEZ, f"rsvp:plato:{inv.id}:RES")
    assert r.status_code == 200, r.text
    db.expire_all()
    assert db.get(Guest, inv.guest_id).rsvp_status == RsvpStatus.CONFIRMED
    assert without_pass(client, env) == ["Familia López"]
    messages = r.json()["messages"]
    assert not any("image" in m or "location" in m for m in messages)  # el broker marcaría el pase como enviado al mandarlas
    assert "no pudimos generar tu pase" in messages[0]["text"]


def test_a_mano_y_reenviar_con_s3_caido_lo_dicen_sin_llamar_al_broker(client, env, s3_down):
    lopez = next(g for g in setup_guests(client, env) if g["phone"] == LOPEZ)
    url = f"/api/v1/events/{env['eid']}/guests/{lopez['id']}"
    r = client.post(f"{url}/rsvp", json={"action": "CONFIRM", "dish": "RES"}, headers=env["h"])
    assert r.status_code == 200, r.text
    assert (r.json()["rsvp_status"], r.json()["pass_not_sent"]) == ("CONFIRMED", "PASS_NOT_GENERATED")
    resend = client.post(f"{url}/pass", headers=env["h"])
    assert (resend.status_code, resend.json()["detail"]["code"]) == (503, "PASS_NOT_GENERATED")
    assert env["jobs"] == []
    assert without_pass(client, env) == ["Familia López"]
