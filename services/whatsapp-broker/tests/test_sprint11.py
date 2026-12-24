"""Sprint 11 en el broker (SPRINT11_DISENO §4, §6.2-§6.4, §8.6): bot de invitados. Los toques rsvp:* van al core-api;
el texto libre pasa por guest_notes (Q8); las dudas usan solo los fragmentos del evento y su recinto; el bot comercial
nunca recupera un fragmento EVENTO; invitaciones masivas con la plantilla."""
import json
import uuid

import httpx
import pytest
from sqlalchemy import select

from app import core_client, guest_notes, guests_bot, llm, outbound, rag, worker
from app.db import engine, messages
from tests.conftest import fake_embed, payload, sign

PHONE = "+528112345678"
INV = str(uuid.uuid4())
EVENT, OTHER_EVENT, LOCATION = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())


def guest_core(core, monkeypatch, guest=True, table=8, cancelled=None):
    """El core-api de invitados en memoria: contexto, RSVP de 2 toques, notas y entregas."""
    base = core_client._post
    state = {"rsvp": [], "notes": [], "delivery": [], "authorize": [], "status": "PENDING"}
    core.update(guests=state)

    def post(path: str, body: dict) -> httpx.Response:
        if path == "guests/context":
            data = {"guest": None, "cancelled": cancelled} if not guest else {
                "invitation_id": INV,
                "guest": {"id": "g1", "first_name": "Familia López", "table_number": table, "rsvp_status": state["status"], "party_size": 4},
                "event": {"id": EVENT, "title": "Boda Camila & Andrés", "event_date": "2027-03-20", "event_type": "BODA"},
                "details": {"host_names": "Camila y Andrés", "dress_code": "Etiqueta rigurosa"},
                "location": {"id": LOCATION, "name": "Salón Gran Imperial", "address": "Av. Roble 300"}}
        elif path == "guests/rsvp":
            state["rsvp"].append(body["tap"])
            if body["tap"].startswith("rsvp:si:"):
                data = {"kind": "SHOW_DISHES", "reason": None, "invitation_id": INV, "qr_code_hash": None, "messages": [
                    {"text": "¡Qué gusto! Elige el platillo:", "buttons": [{"id": f"rsvp:plato:{INV}:{c}", "title": t}
                                                                         for c, t in (("RES", "Res"), ("SALMON", "Salmón"), ("VEGANO", "Vegano"))]},
                    {"text": "Más platillos:", "buttons": [{"id": f"rsvp:plato:{INV}:INFANTIL", "title": "Infantil"}]}]}
            else:
                state["status"] = "CONFIRMED"
                data = {"kind": "PASS", "reason": None, "invitation_id": INV, "qr_code_hash": "h" * 64, "pass_table": 8, "messages": [
                    {"image": {"url": "https://public.s3/get/passes/x.png", "caption": "Familia López · 4 pases · Res ×4 · Mesa 8"}},
                    {"location": {"latitude": 25.65, "longitude": -100.4, "name": "Salón Gran Imperial", "address": "Av. Roble 300"}},
                    {"text": "Si tienes alguna alergia o necesitas silla para bebé, escríbelo aquí."}]}
        elif path == "guests/notes":
            state["notes"].append((body["kind"], body.get("detail")))
            data = {"saved": body.get("detail") or "silla para bebé"}
        elif path.startswith("guests/invitations/"):
            state["delivery"].append((path.split("/")[2], body["status"]))
            data = {"ok": True}
        else:
            return base(path, body)
        return httpx.Response(200, json=data, request=httpx.Request("POST", "http://core/" + path))

    def authorize(tenant_id, kind="COMMERCIAL", guest=None):
        state["authorize"].append((kind, guest))
        if core["blocked"]:
            raise core_client.SendBlocked(core["blocked"])

    monkeypatch.setattr(core_client, "_post", post)
    monkeypatch.setattr(core_client, "authorize_send", authorize)
    return state


class ClassLLM:
    """Modelo de lenguaje falso que contesta con salida estructurada la clase que se le pida."""

    def __init__(self, kind="OTHER", detail=None, raw=None, fail=False):
        self.kind, self.detail, self.raw, self.fail, self.calls, self.busy = kind, detail, raw, fail, [], []

    def chat(self, msgs, busy, schema=None):
        self.calls.append(schema)
        self.busy.append(busy)
        if self.fail:
            raise httpx.ConnectError("sin modelo")
        text = self.raw if self.raw is not None else json.dumps({"kind": self.kind, "detail": self.detail})
        return llm.Reply(text, "falso", "CPU")


def say(client, channel, queue, text=None, reply=None) -> list[dict]:
    raw = payload(channel, text or "x")
    if reply:
        data = json.loads(raw)
        msg = data["entry"][0]["changes"][0]["value"]["messages"][0]
        msg.pop("text")
        msg.update(type="interactive", interactive={"type": "button_reply", "button_reply": reply})
        raw = json.dumps(data).encode()
    with engine.connect() as conn:
        before = conn.execute(select(messages.c.id).where(messages.c.direction == "OUT")).all()
    assert client.post("/api/v1/webhooks/whatsapp", content=raw, headers={"X-Hub-Signature-256": sign(channel, raw)}).status_code == 200
    for mid in queue.pop_due():
        worker.process(queue, mid)
    with engine.connect() as conn:
        rows = conn.execute(select(messages.c.id, messages.c.body).where(messages.c.direction == "OUT").order_by(messages.c.created_at)).all()
    old = {r.id for r in before}
    return [r.body for r in rows if r.id not in old]


# ---------- RSVP en 2 toques ----------
def test_webhook_guarda_el_payload_del_boton_de_la_plantilla(client, channel, queue, core, monkeypatch):
    """Meta manda los botones de una plantilla como type=button con su payload: es el toque 1 (rsvp:si:<id>)."""
    state = guest_core(core, monkeypatch)
    data = json.loads(payload(channel))
    msg = data["entry"][0]["changes"][0]["value"]["messages"][0]
    msg.pop("text")
    msg.update(type="button", button={"payload": f"rsvp:si:{INV}", "text": "Confirmar asistencia"})
    raw = json.dumps(data).encode()
    assert client.post("/api/v1/webhooks/whatsapp", content=raw, headers={"X-Hub-Signature-256": sign(channel, raw)}).status_code == 200
    for mid in queue.pop_due():
        worker.process(queue, mid)
    assert state["rsvp"] == [f"rsvp:si:{INV}"]


def test_r5_dos_toques_dan_botones_de_platillo_y_el_pase_con_ubicacion(client, channel, queue, core, monkeypatch):
    state = guest_core(core, monkeypatch)
    first = say(client, channel, queue, reply={"id": f"rsvp:si:{INV}", "title": "Confirmar asistencia"})
    assert [m["interactive"]["type"] for m in first] == ["button", "button"]  # nunca lista (Q4)
    dish = first[0]["interactive"]["action"]["buttons"][0]["reply"]
    second = say(client, channel, queue, reply=dish)
    assert [m["type"] for m in second] == ["image", "location", "text"]
    assert second[0]["image"]["caption"].startswith("Familia López · 4 pases")
    assert state["rsvp"] == [f"rsvp:si:{INV}", f"rsvp:plato:{INV}:RES"]
    purposes = [(g or {}).get("purpose") for k, g in state["authorize"] if k == "GUESTS"]
    assert purposes == ["DISHES", "DISHES", "PASS", "PASS", "ANSWER"]
    assert next(g for k, g in state["authorize"] if (g or {}).get("purpose") == "PASS") == {
        "invitation_id": INV, "purpose": "PASS", "qr_code_hash": "h" * 64, "pass_table": 8}


def test_un_toque_rsvp_de_quien_no_es_invitado_no_llega_al_bot_comercial(client, channel, queue, core, monkeypatch):
    state = guest_core(core, monkeypatch, guest=False)
    say(client, channel, queue, reply={"id": f"rsvp:no:{INV}", "title": "No podré asistir"})
    assert state["rsvp"] == [f"rsvp:no:{INV}"] and "find-or-create-lead" not in core["tool_calls"]


# ---------- texto libre del invitado (Q8, Q27) ----------
def test_alergia_se_guarda_y_el_bot_repite_lo_que_guardo(client, channel, queue, core, monkeypatch):
    state = guest_core(core, monkeypatch)
    monkeypatch.setattr(guests_bot, "classifier_llm", lambda: ClassLLM("ALLERGY", "alergia a nueces"))
    out = say(client, channel, queue, "mi hija es alérgica a la nuez")
    assert state["notes"] == [("ALLERGY", "alergia a nueces")]
    assert out[-1]["text"]["body"] == "Anoté: alergia a nueces"


def test_silla_para_bebe(client, channel, queue, core, monkeypatch):
    state = guest_core(core, monkeypatch)
    monkeypatch.setattr(guests_bot, "classifier_llm", lambda: ClassLLM("HIGH_CHAIR", None))
    out = say(client, channel, queue, "necesitamos una periquera")
    assert state["notes"] == [("HIGH_CHAIR", "silla para bebé")] and out[-1]["text"]["body"] == "Anoté: silla para bebé"


def test_q27_otro_texto_da_las_gracias_sin_decir_anote(client, channel, queue, core, monkeypatch):
    state = guest_core(core, monkeypatch)
    monkeypatch.setattr(guests_bot, "classifier_llm", lambda: ClassLLM("OTHER"))
    out = say(client, channel, queue, "gracias")
    assert out[-1]["text"]["body"] == "¡Gracias! Si tienes una duda del evento, escríbela aquí." and state["notes"] == []


def test_en_que_mesa_me_toca_sale_del_dato_sin_llm(client, channel, queue, core, monkeypatch):
    guest_core(core, monkeypatch)
    model = ClassLLM("QUESTION")
    monkeypatch.setattr(guests_bot, "classifier_llm", lambda: model)
    out = say(client, channel, queue, "¿En qué mesa me toca?")
    assert out[-1]["text"]["body"] == "Te toca la mesa 8."
    assert model.calls == []  # ni siquiera se clasifica


def test_sin_mesa_responde_aun_no_tienes_mesa(core, monkeypatch):
    ctx = {"guest": {"table_number": None}}
    assert guests_bot.table_answer(ctx) == "Aún no tienes mesa asignada."


def test_en_que_mesa_me_toca_sin_mesa_responde_aun_no_tienes_mesa_asignada(client, channel, queue, core, monkeypatch):
    """PLAN §10 Sprint 11 (S11-4b): por el webhook, con un invitado sin GUESTS.table_id."""
    state = guest_core(core, monkeypatch, table=None)
    model = ClassLLM("QUESTION")
    monkeypatch.setattr(guests_bot, "classifier_llm", lambda: model)
    out = say(client, channel, queue, "¿En qué mesa me toca?")
    assert out[-1]["text"]["body"] == "Aún no tienes mesa asignada."
    assert model.calls == [] and state["notes"] == []


def test_clasificador_q8_en_cpu_con_render_en_curso(client, channel, queue, core, monkeypatch):
    """PLAN §5 (S9-6): con la GPU ocupada por un render, también el clasificador de Q8 corre en CPU."""
    guest_core(core, monkeypatch)
    model = ClassLLM("OTHER")
    monkeypatch.setattr(guests_bot, "classifier_llm", lambda: model)
    for busy in (True, False):
        monkeypatch.setattr(core_client, "gpu_busy", lambda b=busy: b)
        say(client, channel, queue, "gracias")
    assert model.busy == [True, False]


def test_una_duda_del_invitado_solo_busca_en_su_evento_y_su_recinto(client, channel, queue, core, monkeypatch):
    guest_core(core, monkeypatch)
    monkeypatch.setattr(guests_bot, "classifier_llm", lambda: ClassLLM("QUESTION"))
    monkeypatch.setattr(llm, "embed", fake_embed)
    seen = {}

    def answer(tenant_id, question, scope=None, **kw):
        seen["scope"] = scope
        return guests_bot.bot.Answer("El código de vestimenta es etiqueta rigurosa.", "falso", "CPU", False, [], 1)

    monkeypatch.setattr(guests_bot.bot, "answer", answer)
    out = say(client, channel, queue, "¿cuál es el código de vestimenta?")
    assert seen["scope"] == rag.Scope(event_id=EVENT, location_id=LOCATION)
    assert out[-1]["text"]["body"] == "El código de vestimenta es etiqueta rigurosa."


def test_un_numero_que_no_es_invitado_va_al_bot_comercial(client, channel, queue, core, monkeypatch):
    guest_core(core, monkeypatch, guest=False)
    say(client, channel, queue, "Hola, quiero informes para una boda")
    assert "find-or-create-lead" in core["tool_calls"]


# ---------- RAG: el comercial nunca ve EVENTO (§6.4) ----------
def test_el_bot_comercial_nunca_recupera_un_fragmento_evento():
    tid = str(uuid.uuid4())
    docs = [{"source_type": "EVENTO", "source_id": EVENT, "text": "Código de vestimenta de la boda de Camila: etiqueta rigurosa."},
            {"source_type": "EVENTO", "source_id": OTHER_EVENT, "text": "Código de vestimenta de los XV de Sofía: casual."},
            {"source_type": "RECINTO", "source_id": LOCATION, "text": "Recinto: Salón Gran Imperial. Aforo 500 personas."},
            {"source_type": "FAQ", "source_id": "x", "text": "Horario de atención de lunes a sábado."}]
    rag.sync(tid, docs, embed=fake_embed)
    commercial = rag.search(tid, "código de vestimenta de la boda de Camila", k=8, embed=fake_embed)
    assert commercial and all(h.source_type != "EVENTO" for h in commercial)
    mine = rag.search(tid, "código de vestimenta", k=8, embed=fake_embed, scope=rag.Scope(event_id=EVENT, location_id=LOCATION))
    assert {h.text for h in mine} == {docs[0]["text"], docs[2]["text"]}


# ---------- invitaciones masivas ----------
def test_send_guest_invitations_manda_la_plantilla_con_los_botones_de_rsvp(client, channel, core, monkeypatch):
    state = guest_core(core, monkeypatch)
    from tests.conftest import make_channel  # noqa: F401  (el canal ya trae la plantilla hello_world)
    from app.db import templates
    from sqlalchemy import insert
    with engine.begin() as conn:
        conn.execute(insert(templates).values(id=uuid.uuid4(), tenant_id=channel["tenant_id"], channel_id=channel["id"], name="invitacion_evento",
                                              language="es_MX", category="UTILITY", status="APPROVED"))
    inv2 = str(uuid.uuid4())
    job = {"kind": "GUESTS", "action": "SEND_GUEST_INVITATIONS", "tenant_id": str(channel["tenant_id"]), "event_id": EVENT, "items": [
        {"invitation_id": INV, "phone": PHONE, "vars": {"hosts": "Camila y Andrés", "event_type": "Boda", "title": "Boda", "event_date": "2027-03-20",
                                                        "location": "Salón Gran Imperial", "rsvp_deadline": "2027-03-01", "party_size": 4}},
        {"invitation_id": inv2, "phone": "+528129817712", "vars": {"hosts": "Camila y Andrés", "event_type": "Boda", "title": "Boda",
                                                                   "event_date": "2027-03-20", "location": "Salón Gran Imperial", "rsvp_deadline": None,
                                                                   "party_size": 1}}]}
    sent = {"n": 0}
    real = outbound.PROVIDERS["SIMULATOR"].send

    def flaky(ch, to, body):
        sent["n"] += 1
        if to == "+528129817712":
            raise httpx.ConnectError("Meta no responde")
        return real(ch, to, body)

    monkeypatch.setattr(outbound.PROVIDERS["SIMULATOR"], "send", flaky)
    outbound.send_guest_invitations(job)
    with engine.connect() as conn:
        body = conn.execute(select(messages.c.body).where(messages.c.kind == "template")).scalar()
    tpl = body["template"]
    assert tpl["name"] == "invitacion_evento"
    params = [p["text"] for p in tpl["components"][0]["parameters"]]
    assert params == ["Camila y Andrés", "Boda", "20/03/2027", "Salón Gran Imperial", "01/03/2027", "4"]
    assert [c["parameters"][0]["payload"] for c in tpl["components"][1:]] == [f"rsvp:si:{INV}", f"rsvp:no:{INV}"]
    assert [g["purpose"] for k, g in state["authorize"]] == ["INVITATION", "INVITATION"]
    assert state["delivery"] == [(INV, "SENT"), (inv2, "DEAD")]


def test_send_guest_invitations_bloqueado_no_reintenta_ni_marca_dead(channel, core, monkeypatch):
    state = guest_core(core, monkeypatch)
    core["blocked"] = "EVENT_NOT_OPEN"
    outbound.send_guest_invitations({"tenant_id": str(channel["tenant_id"]), "event_id": EVENT, "items": [
        {"invitation_id": INV, "phone": PHONE, "vars": {"hosts": "A", "event_type": "Boda", "title": "B", "event_date": "2027-03-20",
                                                        "location": "S", "rsvp_deadline": None, "party_size": 1}}]})
    assert state["delivery"] == []  # SKIPPED: sent_at nunca se escribió (R3)


# ---------- Q25: el pase de una fila que el salón confirmó a mano ----------
PASS_MESSAGES = [{"image": {"url": "https://public.s3/get/passes/x.png", "caption": "Familia López · 4 pases · Res ×4 · Mesa 8"}},
                 {"location": {"latitude": 25.65, "longitude": -100.4, "name": "Salón Gran Imperial", "address": "Av. Roble 300"}}]


def pass_job(channel) -> dict:
    return {"kind": "GUESTS", "action": "SEND_GUEST_PASS", "tenant_id": str(channel["tenant_id"]), "event_id": EVENT, "phone": PHONE,
            "invitation_id": INV, "qr_code_hash": "h" * 64, "pass_table": 8, "messages": PASS_MESSAGES, "modules": ["WHATSAPP_INVITADOS"]}


def out_bodies() -> list[dict]:
    with engine.connect() as conn:
        return [r.body for r in conn.execute(select(messages.c.body).where(messages.c.direction == "OUT").order_by(messages.c.created_at))]


def approve(channel, name: str) -> None:
    from sqlalchemy import insert

    from app.db import templates
    with engine.begin() as conn:
        conn.execute(insert(templates).values(id=uuid.uuid4(), tenant_id=channel["tenant_id"], channel_id=channel["id"], name=name,
                                              language="es_MX", category="UTILITY", status="APPROVED"))


def test_q25_pase_fuera_de_la_ventana_sale_con_la_plantilla_pase_listo(channel, core, monkeypatch):
    """MrM 22/11/2026: confirmar a mano manda el pase. El invitado no escribió en 24 h: solo una plantilla (con la imagen)."""
    state = guest_core(core, monkeypatch)
    approve(channel, "pase_listo")
    assert outbound.send_guest_pass(pass_job(channel)) == {"ok": True}
    (body,) = out_bodies()
    tpl = body["template"]
    assert tpl["name"] == "pase_listo"
    assert tpl["components"][0] == {"type": "header", "parameters": [{"type": "image", "image": {"link": "https://public.s3/get/passes/x.png"}}]}
    assert tpl["components"][1]["parameters"][0]["text"] == "Familia López · 4 pases · Res ×4 · Mesa 8"
    assert state["authorize"] == [("GUESTS", {"invitation_id": INV, "purpose": "PASS", "qr_code_hash": "h" * 64, "pass_table": 8})]


def test_q25_pase_dentro_de_la_ventana_sale_como_con_el_toque(client, channel, queue, core, monkeypatch):
    state = guest_core(core, monkeypatch)
    say(client, channel, queue, "Hola")  # abre la ventana de 24 h
    state["authorize"].clear()
    before = len(out_bodies())
    outbound.send_guest_pass(pass_job(channel))
    assert [next(k for k in b if k != "type") for b in out_bodies()[before:]] == ["image", "location"]
    assert [g["purpose"] for _, g in state["authorize"]] == ["PASS", "PASS"]


def test_q25_pase_sin_cupo_regresa_429_al_core_api(client, channel, core, monkeypatch):
    import time

    guest_core(core, monkeypatch)
    approve(channel, "pase_listo")
    core["blocked"] = "QUOTA_EXCEEDED"
    raw = json.dumps({**pass_job(channel), "exp": int(time.time()) + 60}).encode()
    r = client.post("/internal/jobs", content=raw, headers={"X-Signature": core_client.sign(raw)})
    assert (r.status_code, r.json()["detail"]["code"]) == (429, "QUOTA_EXCEEDED") and out_bodies() == []


# ---------- clasificador Q8 ----------
def test_classify_usa_la_salida_estructurada_del_modelo():
    model = ClassLLM("QUESTION")
    c = guest_notes.classify("¿tienen opción sin nueces?", model, busy=False)
    assert (c.kind, c.source) == (guest_notes.NoteKind.QUESTION, "LLM")
    assert model.calls[0] == guest_notes.SCHEMA


@pytest.mark.parametrize("model", [ClassLLM(fail=True), ClassLLM(raw="no soy json"), ClassLLM(raw='{"kind": "PIZZA"}'), None])
def test_sin_modelo_o_con_salida_invalida_usa_palabras_clave_y_nunca_lanza(model):
    for text, kind in (("soy alérgico a los mariscos", "ALLERGY"), ("necesitamos una periquera", "HIGH_CHAIR"),
                       ("¿tienen opción sin nueces?", "QUESTION"), ("gracias", "OTHER"), ("a qué hora empieza", "QUESTION")):
        c = guest_notes.classify(text, model, busy=False)
        assert (c.kind.value, c.source) == (kind, "KEYWORDS")


def test_reply_dice_lo_que_se_guardo():
    assert guest_notes.reply("alergia a nueces") == "Anoté: alergia a nueces"


def test_la_suite_de_20_frases_tiene_las_trampas_de_mrm():
    suite = json.loads(open(guest_notes.SUITE, encoding="utf-8").read())
    assert len(suite) == 20
    assert {k: sum(1 for s in suite if s["kind"] == k) for k in ("ALLERGY", "HIGH_CHAIR", "QUESTION", "OTHER")} == {
        "ALLERGY": 6, "HIGH_CHAIR": 4, "QUESTION": 6, "OTHER": 4}
    traps = {s["text"]: s["kind"] for s in suite if s.get("trap")}
    assert traps == {"soy alérgico a los mariscos": "ALLERGY", "¿tienen opción sin nueces?": "QUESTION",
                     "¿el platillo vegano lleva gluten?": "QUESTION", "¿puedo llevar a mi bebé?": "QUESTION"}


def test_fake_llm_de_e2e_clasifica_la_suite_con_salida_estructurada():
    """E2E corre con FakeLLM (§8.6): contesta con JSON válido para el esquema."""
    for s in json.loads(open(guest_notes.SUITE, encoding="utf-8").read()):
        c = guest_notes.classify(s["text"], llm.FakeLLM(), busy=False)
        assert c.source == "LLM"


# ---------- llm.chat con esquema (Q8) ----------
def test_ollama_y_la_nube_piden_salida_estructurada():
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        if request.url.path == "/api/chat":
            return httpx.Response(200, json={"message": {"content": '{"kind": "OTHER", "detail": null}'}})
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"kind": "OTHER", "detail": null}'}}]})

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="http://x")
    llm.OllamaLLM(client).chat([{"role": "user", "content": "gracias"}], False, schema=guest_notes.SCHEMA)
    llm.CloudLLM(client, "modelo").chat([{"role": "user", "content": "gracias"}], False, schema=guest_notes.SCHEMA)
    assert seen[0]["format"] == guest_notes.SCHEMA
    assert seen[1]["response_format"] == {"type": "json_schema", "json_schema": {"name": "respuesta", "schema": guest_notes.SCHEMA, "strict": True}}
