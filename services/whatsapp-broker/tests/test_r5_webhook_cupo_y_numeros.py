"""Webhook con caracteres que la base no guarda (#58), devolución al mes del cobro (#74) y números que cambiaron de dueño (#80)."""
import json
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import select, update

from app import core_client, outbound, providers, worker
from app.db import contacts, engine, messages
from tests.conftest import make_channel, sign
from tests.test_cliente_sin_telefono import ANA, NEW, PHONE, hook, leads, people, sent  # noqa: F401
from tests.test_conversaciones_que_se_juntan import MOVED, WA, out, told  # noqa: F401
from tests.test_sprint11 import guest_core

CHARGED = "2027-03-31T23:59:00+00:00"


@pytest.mark.parametrize("bad", ["hola\x00 boda", "hola\ud83d boda"])
def test_un_caracter_que_la_base_no_guarda_no_tira_el_lote(client, channel, bad):
    phones = ("5218110000001", "5218110000002")
    value = {"metadata": {"phone_number_id": channel["phone_number_id"]}, "contacts": [{"wa_id": p, "profile": {"name": bad}} for p in phones],
             "messages": [{"from": p, "id": f"wamid.{p}", "type": "text", "text": {"body": t}} for p, t in zip(phones, (bad, "Hola"))]}
    raw = json.dumps({"entry": [{"changes": [{"field": "messages", "value": value}]}]}).encode()
    assert client.post("/api/v1/webhooks/whatsapp", content=raw, headers={"X-Hub-Signature-256": sign(channel, raw)}).status_code == 200
    with engine.connect() as conn:
        assert {m["text"] for m in conn.execute(select(messages.c.body)).scalars()} == {"hola boda", "Hola"}


def test_el_mensaje_rechazado_dice_cuando_se_cobro(client, queue, channel, core, monkeypatch):
    seen, fake = [], core_client._post
    monkeypatch.setattr(core_client, "authorize_send", lambda *a, **k: CHARGED)
    monkeypatch.setattr(core_client, "_post", lambda path, body: seen.append((path, body)) or fake("tools/x" if path == "send-failed" else path, body))
    monkeypatch.setattr(providers.SimulatorProvider, "send", lambda *a: (_ for _ in ()).throw(httpx.ConnectError("sin red")))
    hook(client, channel, queue, phone=WA)
    assert [b["charged_at"] for p, b in seen if p == "send-failed"] == [CHARGED]


def test_authorize_send_regresa_cuando_se_cobro(monkeypatch):
    monkeypatch.setattr(core_client, "_post", lambda path, body: httpx.Response(
        200, json={"ok": True, "charged_at": CHARGED}, request=httpx.Request("POST", "http://core/" + path)))
    assert core_client.authorize_send("t") == CHARGED


def _moved(client, channel, queue):
    """Ana cambió de número y todavía no escribe desde el nuevo: su conversación conserva el viejo."""
    hook(client, channel, queue, phone=WA, user_id=ANA)
    hook(client, channel, queue, user_id=NEW, **MOVED)
    return people()[PHONE, NEW]


@pytest.mark.parametrize("known", ["después del cambio", "antes del cambio", "no se sabe"])
def test_un_envio_al_numero_heredado_llega_a_su_dueno_de_hoy(client, queue, channel, leads, out, told, known):  # noqa: F811
    ana, now = _moved(client, channel, queue), datetime.now(timezone.utc)
    since = {"después del cambio": now + timedelta(seconds=1), "antes del cambio": now - timedelta(days=1), "no se sabe": None}[known]
    out[0].clear()
    outbound.run({"tenant_id": str(channel["tenant_id"]), "action": "SEND_TEXT", "text": "Hola Beto", "template": "hello_world", "phone": PHONE,
                  "phone_since": since.isoformat() if since else None})
    if known != "después del cambio":
        assert out[0] == [NEW]  # sigue siendo Ana
        return
    assert out[0] == [PHONE] and people()[PHONE, None].id != ana.id and people()[None, NEW].id == ana.id
    worker.recover(queue)
    assert list(told[-1]["lost"]) == [PHONE]  # el core-api quita ese número de lo que era de Ana


def test_quien_toca_una_invitacion_de_otro_numero_recibe_la_explicacion(client, queue, channel, core, monkeypatch):
    state, inv = guest_core(core, monkeypatch), str(uuid.uuid4())
    base = core_client._post
    detail = {"code": "OTHER_NUMBER", "invitation_id": inv, "message": "Esta invitación ahora está registrada con otro número."}
    monkeypatch.setattr(core_client, "_post", lambda path, body: httpx.Response(
        404, json={"detail": detail}, request=httpx.Request("POST", "http://core/")) if path == "guests/rsvp" else base(path, body))
    hook(client, channel, queue, phone=WA, reply=f"rsvp:si:{inv}")
    [m] = sent()
    assert m.body["text"]["body"] == detail["message"] and state["authorize"] == [("GUESTS", {"invitation_id": inv, "purpose": "ANSWER"})]


def test_antes_de_contestar_solo_se_avisan_los_cambios_de_ese_salon(client, queue, channel, told, leads):  # noqa: F811
    other = make_channel()
    hook(client, other, queue, phone="5218110000009")
    pending = {"pending": {"lost": {PHONE: datetime.now(timezone.utc).isoformat()}}}
    with engine.begin() as conn:
        conn.execute(update(contacts).where(contacts.c.tenant_id == other["tenant_id"]).values(state=pending))
    hook(client, channel, queue, phone=WA)
    assert told == []


def test_un_canal_con_nul_se_rechaza_sin_error_del_servidor(client, channel):
    raw = b'{"entry":[{"changes":[{"value":{"metadata":{"phone_number_id":"x\\u0000"}}}]}]}'
    r = client.post("/api/v1/webhooks/whatsapp", content=raw, headers={"X-Hub-Signature-256": "sha256=mala"})
    assert r.status_code == 401
