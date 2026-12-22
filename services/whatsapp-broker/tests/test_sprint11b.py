"""Sprint 11b en el broker (SPRINT11B_DISENO §4.3, §5.5): encuesta C05, aviso de cancelación y borrado P-45."""
import json
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import insert, select, update

from app import core_client, maintenance, outbound, providers
from app.db import bot_turns, contacts, engine, messages, templates
from tests.conftest import make_channel
from tests.test_sprint11 import PHONE, guest_core, say

SURVEY, NOTICE = str(uuid.uuid4()), str(uuid.uuid4())
VARS = {"name": "Familia López", "event": "Boda Camila & Andrés", "location": "Salón Gran Imperial"}
CANCEL = {**VARS, "event_date": "2027-03-20", "detail": "Si tienes dudas, escribe al salón."}


@pytest.fixture
def salon():
    channel = make_channel()
    with engine.begin() as conn:
        for name in ("encuesta_evento", "aviso_cancelacion"):
            conn.execute(insert(templates).values(id=uuid.uuid4(), tenant_id=channel["tenant_id"], channel_id=channel["id"], name=name,
                                                  language="es_MX", category="UTILITY", status="APPROVED"))
    return channel


def surveys_core(monkeypatch, comment=404, tenant_id=None):
    """Suma las rutas de la encuesta al core-api en memoria; devuelve lo que recibió."""
    base, seen = core_client._post, []

    def post(path, body):
        if not path.startswith(("surveys/", "retention/", "cancel-notices/")):
            return base(path, body)
        seen.append((path, body))
        code, data = 200, {"ok": True}
        if path == "surveys/tap":
            data = {"survey_id": SURVEY, "message": {"text": "¿Y el *banquete*?", "buttons": [
                {"id": f"enc:{SURVEY}:banquet:{v}", "title": t} for t, v in (("5 · Excelente", "5"), ("4 · Muy bien", "4"), ("1 a 3", "bajo"))]}}
        elif path == "cancel-notices/due":
            data = {"items": [{"notice_id": NOTICE, "tenant_id": tenant_id, "phone": PHONE, "vars": CANCEL}]}
        elif path == "surveys/comment":
            code, data = comment, {"survey_id": SURVEY, "message": {"text": "¡Gracias por tu comentario!"}}
        return httpx.Response(code, json=data, request=httpx.Request("POST", "http://core/" + path))

    monkeypatch.setattr(core_client, "_post", post)
    return seen


def outs(channel):
    with engine.connect() as conn:
        return [r.body for r in conn.execute(select(messages).where(messages.c.channel_id == channel["id"], messages.c.direction == "OUT")
                                             .order_by(messages.c.created_at))]


def open_contact(channel, phone=PHONE, lead_id=None):
    cid = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(insert(contacts).values(id=cid, tenant_id=channel["tenant_id"], channel_id=channel["id"], phone=phone, lead_id=lead_id))
    return cid


def message(channel, contact_id, created_at):
    mid = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(insert(messages).values(id=mid, tenant_id=channel["tenant_id"], channel_id=channel["id"], contact_id=contact_id, direction="IN",
                                             kind="text", sender="CONTACT", body={"text": "x"}, status="DONE", created_at=created_at))
        conn.execute(insert(bot_turns).values(id=uuid.uuid4(), tenant_id=channel["tenant_id"], message_id=mid, model="m", device="-", answer="x", latency_ms=1))
    return mid


# ---------- C05 ----------
def test_el_tick_manda_la_plantilla_de_la_encuesta_con_sus_3_botones(core, monkeypatch, salon):
    guest_core(core, monkeypatch)
    item = {"survey_id": SURVEY, "tenant_id": str(salon["tenant_id"]), "phone": PHONE, "vars": VARS}
    monkeypatch.setattr(core_client, "maintenance", lambda path: {"items": [item] if path == "surveys/due" else [], "events": []})
    maintenance.tick()
    [body] = outs(salon)
    assert body["template"]["name"] == "encuesta_evento"
    [text, *buttons] = body["template"]["components"]
    assert [p["text"] for p in text["parameters"]] == [VARS["name"], VARS["event"], VARS["location"]]
    assert [b["parameters"][0]["payload"] for b in buttons] == [f"enc:{SURVEY}:salon:{v}" for v in ("5", "4", "bajo")]
    assert core["guests"]["authorize"] == [("GUESTS", {"survey_id": SURVEY, "purpose": "SURVEY"})]


def test_un_toque_de_la_encuesta_va_al_core_api_aunque_un_vendedor_tomo_la_conversacion(client, core, monkeypatch, queue, salon):
    state = guest_core(core, monkeypatch, guest=False)
    seen = surveys_core(monkeypatch)
    open_contact(salon)
    with engine.begin() as conn:
        conn.execute(update(contacts).values(mode="HUMAN"))
    say(client, salon, queue, reply={"id": f"enc:{SURVEY}:salon:5", "title": "5 · Excelente"})
    assert seen[0][0] == "surveys/tap" and seen[0][1]["tap"] == f"enc:{SURVEY}:salon:5" and seen[0][1]["phone"] == PHONE
    [body] = outs(salon)
    assert [b["reply"]["title"] for b in body["interactive"]["action"]["buttons"]] == ["5 · Excelente", "4 · Muy bien", "1 a 3"]
    assert state["authorize"] == [("GUESTS", {"survey_id": SURVEY, "purpose": "ANSWER"})]


def asked(channel, contact_id, body, **values):
    with engine.begin() as conn:
        conn.execute(insert(messages).values(id=uuid.uuid4(), tenant_id=channel["tenant_id"], channel_id=channel["id"], contact_id=contact_id, direction="OUT",
                                             kind="text", sender="BOT", body=body, status="SENT", **values))


@pytest.mark.parametrize("mode", ["BOT", "HUMAN"])
def test_el_texto_que_contesta_a_la_encuesta_es_el_comentario(client, core, monkeypatch, queue, salon, mode):
    guest_core(core, monkeypatch, guest=False)
    seen = surveys_core(monkeypatch, comment=200)
    say(client, salon, queue, reply={"id": f"enc:{SURVEY}:service:5", "title": "5 · Excelente"})
    with engine.begin() as conn:
        conn.execute(update(contacts).values(mode=mode))
    say(client, salon, queue, "Faltó hielo en la barra")
    assert (seen[-1][0], seen[-1][1]["survey_id"], seen[-1][1]["text"]) == ("surveys/comment", SURVEY, "Faltó hielo en la barra")
    assert outs(salon)[-1]["text"]["body"] == "¡Gracias por tu comentario!"


@pytest.mark.parametrize("last,text", [
    ({"text": {"body": "¿Alguien tiene alergia?"}}, "Soy alérgico a la nuez"),  # lo último fue de otro flujo o de un vendedor
    ({"text": {"body": "¿Algo que podamos mejorar?"}, "survey_id": SURVEY}, "Quiero hablar con un asesor"),
    ({"text": {"body": "¿Algo que podamos mejorar?"}, "survey_id": SURVEY}, "Quiero cotizar una boda"),
])
def test_un_texto_que_no_contesta_a_la_encuesta_sigue_su_ruta(client, core, monkeypatch, queue, salon, last, text):
    guest_core(core, monkeypatch, guest=False)
    seen = surveys_core(monkeypatch, comment=200)
    asked(salon, open_contact(salon), last)
    say(client, salon, queue, text)
    assert seen == [] and len(outs(salon)) > 1


def test_si_el_proveedor_falla_la_encuesta_queda_para_el_siguiente_tick(core, monkeypatch, salon):
    guest_core(core, monkeypatch)
    seen = surveys_core(monkeypatch)
    monkeypatch.setattr(providers.PROVIDERS["SIMULATOR"], "send", lambda *a: (_ for _ in ()).throw(httpx.ConnectError("sin red")))
    outbound.send_survey({"survey_id": SURVEY, "tenant_id": str(salon["tenant_id"]), "phone": PHONE, "vars": VARS})
    assert [p for p, _ in seen] == [f"surveys/{SURVEY}/failed"]
    core["blocked"] = "QUOTA_EXCEEDED"  # sin cupo el core-api ya la marcó (Q37): no se regresa
    outbound.send_survey({"survey_id": SURVEY, "tenant_id": str(salon["tenant_id"]), "phone": PHONE, "vars": VARS})
    assert len(seen) == 1


# ---------- P-42 ----------
def cancel_job(client, salon, **extra):
    raw = json.dumps({"kind": "COMMERCIAL", "modules": ["WHATSAPP_COMERCIAL"], "action": "SEND_CANCEL_NOTICE", "tenant_id": str(salon["tenant_id"]),
                      "exp": datetime.now(timezone.utc).timestamp() + 60, "host": {"phone": "+528110000000", "lead_id": str(uuid.uuid4()), "vars": CANCEL}, **extra}).encode()
    return client.post("/internal/jobs", content=raw, headers={"X-Signature": core_client.sign(raw)})


def test_el_aviso_de_cancelacion_va_al_anfitrion_y_a_los_invitados(client, core, monkeypatch, salon):
    state = guest_core(core, monkeypatch)
    seen = surveys_core(monkeypatch, tenant_id=str(salon["tenant_id"]))
    r = cancel_job(client, salon)
    assert (r.status_code, r.json()["host_error"]) == (202, None)
    bodies = outs(salon)
    assert [b["template"]["name"] for b in bodies] == ["aviso_cancelacion"] * 2
    assert [p["text"] for p in bodies[0]["template"]["components"][0]["parameters"]] == [VARS["name"], VARS["event"], "20/03/2027", VARS["location"], CANCEL["detail"]]
    assert state["authorize"] == [("COMMERCIAL", None), ("GUESTS", {"notice_id": NOTICE, "purpose": "CANCEL_NOTICE"})]
    monkeypatch.setattr(providers.PROVIDERS["SIMULATOR"], "send", lambda *a: (_ for _ in ()).throw(httpx.ConnectError("sin red")))
    maintenance.send_cancel_notices()
    assert seen[-1][0] == f"cancel-notices/{NOTICE}/failed"


def test_si_no_le_llega_al_anfitrion_el_portal_se_entera(client, core, monkeypatch, salon):
    guest_core(core, monkeypatch)
    core["blocked"] = "QUOTA_EXCEEDED"
    assert cancel_job(client, salon).json()["host_error"] == "QUOTA_EXCEEDED"


# ---------- P-45 ----------
def test_p45_borra_hasta_el_corte_y_respeta_a_un_lead(core, monkeypatch, salon):
    now = datetime.now(timezone.utc)
    old, mixed, lead = open_contact(salon), open_contact(salon, "+528100000001"), open_contact(salon, "+528100000002", lead_id=uuid.uuid4())
    message(salon, old, now - timedelta(days=90))
    message(salon, mixed, now - timedelta(days=90))
    kept = {message(salon, mixed, now + timedelta(minutes=1)), message(salon, lead, now - timedelta(days=90))}
    done = []

    def core_api(path):
        if path in ("cancel-notices/due", "surveys/due"):
            return {"items": []}
        if path == "retention/due":
            return {"events": [{"event_id": "e1", "tenant_id": str(salon["tenant_id"]), "cutoff": now.isoformat(),
                                "phones": [PHONE, "+528100000001", "+528100000002", "+528100000003"]}]}
        done.append(path)
        return {"purged": True}

    monkeypatch.setattr(core_client, "maintenance", core_api)
    maintenance.tick()
    maintenance.tick()  # repetir no hace daño
    with engine.connect() as conn:
        assert set(conn.execute(select(messages.c.id)).scalars()) == kept
        assert set(conn.execute(select(bot_turns.c.message_id)).scalars()) == kept
        assert set(conn.execute(select(contacts.c.id)).scalars()) == {mixed, lead}
    assert done == ["retention/e1/done"] * 2


def test_p45_no_borra_la_conversacion_del_mismo_telefono_en_otro_salon(core, salon):
    other = make_channel()
    contact = open_contact(other)
    message(other, contact, datetime.now(timezone.utc) - timedelta(days=90))
    maintenance.forget(str(salon["tenant_id"]), PHONE, datetime.now(timezone.utc))
    with engine.connect() as conn:
        assert conn.execute(select(contacts.c.id)).scalars().all() == [contact]


def test_si_el_core_api_no_responde_el_tick_no_tumba_el_hilo(monkeypatch):
    calls = []

    def down(path):
        calls.append(path)
        raise httpx.ConnectError("caído")

    monkeypatch.setattr(core_client, "maintenance", down)
    maintenance.tick()
    assert calls == ["cancel-notices/due", "surveys/due", "retention/due"]
