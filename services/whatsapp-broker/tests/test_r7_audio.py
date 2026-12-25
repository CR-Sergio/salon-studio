"""Audios, fotos y reacciones (#116): captura del prospecto (Op §2.1) sin abrir prospectos a invitados (SPRINT11_DISENO §4)."""
import json

import httpx
import pytest
from sqlalchemy import select

from app import core_client, worker
from app.db import contacts, engine, messages
from tests.conftest import payload, sign

INVITATION, SURVEY = "33333333-3333-3333-3333-333333333333", "44444444-4444-4444-4444-444444444444"
AUDIO = {"type": "audio", "audio": {"id": "123"}}


def _send(client, channel, queue, msg):
    data = json.loads(payload(channel))
    incoming = data["entry"][0]["changes"][0]["value"]["messages"][0]
    incoming.pop("text")
    incoming.update(msg)
    raw = json.dumps(data).encode()
    assert client.post("/api/v1/webhooks/whatsapp", content=raw, headers={"X-Hub-Signature-256": sign(channel, raw)}).status_code == 200
    for mid in queue.pop_due():
        worker.process(queue, mid)


def _rows(direction):
    with engine.connect() as conn:
        return list(conn.execute(select(messages).where(messages.c.direction == direction).order_by(messages.c.created_at)))


@pytest.fixture
def authorized(core, monkeypatch):
    seen = []
    monkeypatch.setattr(core_client, "authorize_send", lambda tenant_id, kind="COMMERCIAL", guest=None: seen.append((kind, guest)))
    return seen


def _context(monkeypatch, data):
    monkeypatch.setattr(core_client, "guests", lambda path, tenant_id, **body: httpx.Response(200, json=data, request=httpx.Request("POST", "http://core/x")))


@pytest.mark.parametrize("kind", ["audio", "image"])
def test_prospecto_que_empieza_con_audio_o_foto_llega_al_crm(client, channel, queue, core, kind):
    _send(client, channel, queue, {"type": kind, kind: {"id": "123"}})
    assert list(core["leads"]) == ["+528112345678"]
    with engine.connect() as conn:
        assert str(conn.scalar(select(contacts.c.lead_id))) == core["leads"]["+528112345678"]["lead_id"]
    assert [m.body["text"]["body"] for m in _rows("OUT")] == [worker.UNSUPPORTED]


def test_audio_de_un_invitado_no_crea_lead(client, channel, queue, core, authorized, monkeypatch):
    _context(monkeypatch, {"guest": {"table_number": 8}, "invitation_id": INVITATION, "event": {"id": "e"}, "location": {"id": "l"}})
    _send(client, channel, queue, AUDIO)
    assert core["leads"] == {}
    assert authorized == [("GUESTS", {"invitation_id": INVITATION, "purpose": "ANSWER"})]


def test_audio_de_un_invitado_de_evento_cancelado_no_crea_lead(client, channel, queue, core, authorized, monkeypatch):
    _context(monkeypatch, {"cancelled": {"event": "la boda de Ana", "invitation_id": INVITATION}})
    _send(client, channel, queue, AUDIO)
    assert core["leads"] == {}
    assert [kind for kind, _ in authorized] == ["GUESTS"]


def test_audio_que_contesta_la_encuesta_no_crea_lead(client, channel, queue, core, authorized, monkeypatch):
    _context(monkeypatch, {})
    monkeypatch.setattr(worker.guests_bot, "_open_survey", lambda contact_id: (SURVEY, "COMMENT"))
    _send(client, channel, queue, AUDIO)
    assert core["leads"] == {}
    assert authorized == [("GUESTS", {"survey_id": SURVEY, "purpose": "ANSWER", "phase": "COMMENT"})]


@pytest.mark.parametrize("kind", ["image", "video", "document"])
def test_el_texto_que_acompana_un_archivo_se_guarda(client, channel, queue, core, kind):
    _send(client, channel, queue, {"type": kind, kind: {"id": "1", "caption": "Aquí está mi comprobante del anticipo"}})
    assert _rows("IN")[0].body == {"unsupported": kind, "text": "Aquí está mi comprobante del anticipo"}


def test_una_reaccion_no_se_contesta_ni_gasta_cupo(client, channel, queue, core):
    _send(client, channel, queue, {"type": "reaction", "reaction": {"message_id": "wamid.x", "emoji": "\U0001F44D"}})
    assert (core["authorized"], _rows("IN"), _rows("OUT")) == (0, [], [])
