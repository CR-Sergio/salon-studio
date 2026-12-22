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

SURVEY = str(uuid.uuid4())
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


def surveys_core(monkeypatch, comment=404):
    """Suma las rutas de la encuesta al core-api en memoria; devuelve lo que recibió."""
    base, seen = core_client._post, []

    def post(path, body):
        if not path.startswith(("surveys/", "retention/")):
            return base(path, body)
        seen.append((path, body))
        code, data = 200, {"ok": True}
        if path == "surveys/tap":
            data = {"survey_id": SURVEY, "message": {"text": "¿Y el *banquete*?", "buttons": [
                {"id": f"enc:{SURVEY}:banquet:{v}", "title": t} for t, v in (("5 · Excelente", "5"), ("4 · Muy bien", "4"), ("1 a 3", "bajo"))]}}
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
    monkeypatch.setattr(core_client, "maintenance", lambda path: {"items": [item], "events": []})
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


def test_el_texto_despues_de_calificar_es_el_comentario_y_si_no_sigue_la_ruta_de_siempre(client, core, monkeypatch, queue, salon):
    guest_core(core, monkeypatch, guest=False)
    surveys_core(monkeypatch, comment=200)
    say(client, salon, queue, "Faltó hielo en la barra")
    assert [b["text"]["body"] for b in outs(salon)] == ["¡Gracias por tu comentario!"]
    surveys_core(monkeypatch, comment=404)
    say(client, salon, queue, "Quiero cotizar una boda")
    assert len(outs(salon)) > 1 and "comentario" not in json.dumps(outs(salon)[-1], ensure_ascii=False)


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
                      "exp": datetime.now(timezone.utc).timestamp() + 60, "host": {"phone": "+528110000000", "lead_id": str(uuid.uuid4()), "vars": CANCEL},
                      "guests": [{"phone": PHONE, "invitation_id": SURVEY, "vars": CANCEL}], **extra}).encode()
    return client.post("/internal/jobs", content=raw, headers={"X-Signature": core_client.sign(raw)})


def test_el_aviso_de_cancelacion_va_al_anfitrion_y_a_los_invitados(client, core, monkeypatch, salon):
    state = guest_core(core, monkeypatch)
    r = cancel_job(client, salon)
    assert (r.status_code, r.json()["host_error"], r.json()["queued"]) == (202, None, 1)
    bodies = outs(salon)
    assert [b["template"]["name"] for b in bodies] == ["aviso_cancelacion"] * 2
    assert [p["text"] for p in bodies[0]["template"]["components"][0]["parameters"]] == [VARS["name"], VARS["event"], "20/03/2027", VARS["location"], CANCEL["detail"]]
    assert state["authorize"] == [("COMMERCIAL", None), ("GUESTS", {"invitation_id": SURVEY, "purpose": "CANCEL_NOTICE"})]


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
        if path == "surveys/due":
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
    assert calls == ["surveys/due", "retention/due"]
