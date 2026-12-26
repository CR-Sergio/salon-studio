"""#120 · Invitaciones y pases: el «failed» de Meta llega al core-api una sola vez (DECISIONES «Envío que Meta rechaza»),
sin canal o sin plantilla el portal recibe 409 y sin cupo para la ubicación el pase cuenta como enviado (Q25)."""
import json
import time
import uuid

import httpx
import pytest
from sqlalchemy import select, update

from app import core_client, outbound
from app.db import channels, engine, messages
from tests.conftest import payload, sign
from tests.test_sprint11 import EVENT, INV, PHONE, approve, guest_core, out_bodies, pass_job, say

CHARGED = "2026-12-25T10:00:00+00:00"


@pytest.fixture
def failures(core, monkeypatch):
    guest_core(core, monkeypatch)
    base, seen = core_client._post, []
    monkeypatch.setattr(core_client, "authorize_send", lambda *a, **k: CHARGED)

    def post(path, body):
        if path != "send-failed":
            return base(path, body)
        seen.append(body)
        return httpx.Response(200, json={"ok": True}, request=httpx.Request("POST", "http://core/" + path))

    monkeypatch.setattr(core_client, "_post", post)
    return seen


def invitations_job(channel) -> dict:
    item = {"invitation_id": INV, "phone": PHONE, "vars": {"hosts": "Camila y Andrés", "event_type": "Boda", "title": "Boda",
                                                          "event_date": "2027-03-20", "location": "Salón", "rsvp_deadline": None, "party_size": 1}}
    return {"kind": "GUESTS", "action": "SEND_GUEST_INVITATIONS", "tenant_id": str(channel["tenant_id"]), "event_id": EVENT, "items": [item],
            "modules": ["WHATSAPP_INVITADOS"]}


def post_job(client, job):
    raw = json.dumps({**job, "exp": int(time.time()) + 60}).encode()
    return client.post("/internal/jobs", content=raw, headers={"X-Signature": core_client.sign(raw)})


def meta_status(client, channel, provider_id, status):
    raw = payload(channel, statuses=[{"id": provider_id, "status": status, "recipient_id": "5218112345678"}])
    return client.post("/api/v1/webhooks/whatsapp", content=raw, headers={"X-Hub-Signature-256": sign(channel, raw)})


def sent(kind: str) -> str:
    with engine.connect() as conn:
        return conn.execute(select(messages.c.provider_message_id).where(messages.c.direction == "OUT", messages.c.kind == kind)).scalar_one()


def reported(failures) -> list[tuple]:
    return [(b.get("guest"), b["charged_at"], b.get("provider_message_id")) for b in failures]


def test_failed_de_la_invitacion_llega_al_core_una_sola_vez(client, channel, failures):
    approve(channel, "invitacion_evento")
    outbound.send_guest_invitations(invitations_job(channel))
    pid = sent("template")
    assert meta_status(client, channel, pid, "failed").status_code == 200
    assert meta_status(client, channel, pid, "failed").status_code == 200
    assert reported(failures) == [({"invitation_id": INV, "purpose": "INVITATION"}, CHARGED, pid)]


def test_failed_del_pase_quita_la_marca_y_el_de_su_ubicacion_solo_devuelve_cupo(client, channel, queue, failures):
    say(client, channel, queue, "Hola")
    assert post_job(client, pass_job(channel)).status_code == 200
    image, location = sent("image"), sent("location")
    for pid in (image, location):
        assert meta_status(client, channel, pid, "failed").status_code == 200
    assert reported(failures) == [({"invitation_id": INV, "purpose": "PASS"}, CHARGED, image), (None, CHARGED, location)]


def test_failed_no_se_pierde_si_el_core_no_contesta(client, channel, failures, monkeypatch):
    approve(channel, "invitacion_evento")
    outbound.send_guest_invitations(invitations_job(channel))
    pid, up = sent("template"), core_client._post

    def down(path, body):
        raise httpx.ConnectError("core caído")

    monkeypatch.setattr(core_client, "_post", down)
    with pytest.raises(httpx.ConnectError):  # 500 para Meta, que lo reintenta
        meta_status(client, channel, pid, "failed")
    monkeypatch.setattr(core_client, "_post", up)
    assert meta_status(client, channel, pid, "failed").status_code == 200
    assert [b["provider_message_id"] for b in failures] == [pid]


def test_un_failed_despues_de_entregado_no_toca_la_invitacion(client, channel, failures):
    approve(channel, "invitacion_evento")
    outbound.send_guest_invitations(invitations_job(channel))
    pid = sent("template")
    for status in ("delivered", "failed"):
        assert meta_status(client, channel, pid, status).status_code == 200
    assert failures == []


@pytest.mark.parametrize("enabled,code", [(False, "NO_CHANNEL"), (True, "TEMPLATE_NOT_APPROVED")])
def test_sin_canal_o_sin_plantilla_el_portal_recibe_el_motivo(client, channel, failures, enabled, code):
    with engine.begin() as conn:
        conn.execute(update(channels).values(enabled=enabled))
    r = post_job(client, invitations_job(channel))
    assert (r.status_code, r.json().get("detail", {}).get("code"), out_bodies()) == (409, code, [])


def test_sin_cupo_para_la_ubicacion_el_pase_cuenta_como_enviado(client, channel, queue, failures, monkeypatch):
    say(client, channel, queue, "Hola")
    left = [1]

    def one_message(tenant_id, kind="COMMERCIAL", guest=None):
        if not left[0]:
            raise core_client.SendBlocked("QUOTA_EXCEEDED")
        left[0] -= 1

    monkeypatch.setattr(core_client, "authorize_send", one_message)
    assert post_job(client, pass_job(channel)).status_code == 200
