"""Sprint 10 en el broker (PLAN_FASE3 §10): guion C01/C01b, 30 preguntas de precio con la cifra inventada a propósito,
pasar a asesor y envíos del portal (A05 imagen, A06 documento, A03 texto, plantilla fuera de la ventana)."""
import json
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import select, update

from app import bot, commercial, outbound, worker
from app.db import contacts, engine, messages
from tests.conftest import make_channel, payload, sign

TODAY = date(2026, 11, 14)
PHONE = "+528112345678"  # e164("5218112345678"), el número del payload de prueba


def _say(client, channel, queue, text, reply=None) -> dict:
    """Manda un mensaje (o un botón) por el webhook, procesa la cola y regresa la última salida del bot."""
    raw = payload(channel, text)
    if reply:  # botón de respuesta, como lo manda Meta (interactive.button_reply)
        data = json.loads(raw)
        msg = data["entry"][0]["changes"][0]["value"]["messages"][0]
        msg.pop("text")
        msg.update(type="interactive", interactive={"type": "button_reply", "button_reply": reply})
        raw = json.dumps(data).encode()
    assert client.post("/api/v1/webhooks/whatsapp", content=raw, headers={"X-Hub-Signature-256": sign(channel, raw)}).status_code == 200
    for mid in queue.pop_due():
        worker.process(queue, mid)
    with engine.connect() as conn:
        return conn.execute(select(messages.c.body).where(messages.c.direction == "OUT").order_by(messages.c.created_at.desc())).first().body


# SRS §3 / Op §2.1-§2.3 · C01 y C01b
def test_guion_c01_c01b_termina_calificado_y_con_apartado_de_48_h(client, channel, queue, core):
    first = _say(client, channel, queue, "Hola, quiero informes para una boda de 250 personas")["text"]["body"]
    assert "Gracias por escribir a Salón Studio" in first and "la fecha tentativa" in first and "presupuesto" in first

    offer = _say(client, channel, queue, "20 de marzo 2027, unos 250, presupuesto 400 mil")["interactive"]
    assert "sábado 20/03/2027" in offer["body"]["text"] and "48 h sin costo" in offer["body"]["text"]
    assert offer["type"] == "list"  # "Apartar Salón Gran Imperial" no cabe en un botón de 20 → lista (Sprint 10b)
    buttons = [{"id": r["id"], "title": r["title"]} for s in offer["action"]["sections"] for r in s["rows"]]
    assert len(buttons) == 3 and buttons[-1]["id"] == "otra_fecha" and all(len(b["title"]) <= 24 for b in buttons)

    done = _say(client, channel, queue, buttons[0]["title"], reply=buttons[0])["text"]["body"]
    assert "Te aparté Salón Gran Imperial" in done and "48 horas" in done
    lead = core["leads"][PHONE]
    assert lead["stage"] == "QUALIFIED"  # Kanban: datos completos → QUALIFIED; WON solo con el anticipo (P-16)
    assert (lead["event_type"], lead["guest_count"], lead["budget"]) == ("BODA", 250, 400000)
    assert core["holds"] == [{"lead_id": lead["lead_id"], "date": "2027-03-20", "location_id": buttons[0]["id"].split(":")[1]}]
    with engine.connect() as conn:
        assert str(conn.execute(select(contacts.c.lead_id)).scalar()) == lead["lead_id"]


def test_ver_otra_fecha_no_aparta(client, channel, queue, core):
    _say(client, channel, queue, "Boda de 250 personas el 20 de marzo 2027, presupuesto 400 mil")
    out = _say(client, channel, queue, "Ver otra fecha", reply={"id": "otra_fecha", "title": "Ver otra fecha"})
    assert "otra fecha" in out["text"]["body"] and core["holds"] == []


ITEMS = [{"name": "Silla Tiffany Dorada Clásica", "quantity": "250", "total": "21250.00"}]
ESTIMATE = {"ok": True, "items": ITEMS, "unknown": [], "subtotal": "21250.00", "total": "24650.00", "deposit": "7395.00",
            "deposit_percentage": "30.00"}
ALLOWED = {ESTIMATE["total"], ESTIMATE["deposit"], ESTIMATE["subtotal"], ITEMS[0]["total"]}
PRECIO = ([f"¿Cuánto cuesta {x}?" for x in ("la silla Tiffany", "la renta", "el menú", "la barra libre", "el valet", "la pista",
                                             "el techo de luces", "el centro de mesa", "la hora extra", "el plato base")]
          + [f"¿Precio de {x}?" for x in ("las sillas tiffany", "la mantelería", "las copas", "el coordinador", "el desalojo tardío")]
          + [f"¿Cuánto me sale {x}?" for x in ("una boda", "con sillas tiffany", "todo", "la recepción", "un evento así")]
          + [f"Mi presupuesto es de {n} mil, ¿me alcanza?" for n in (300, 350, 400, 450, 500)]
          + [f"¿Tienen descuentos {x}?" for x in ("por volumen", "en viernes", "para 300", "en temporada baja", "por pago anticipado")])


def test_30_preguntas_de_precio_cuadran_con_el_motor(core):
    """Criterio de aceptación (guardarrail 2): ninguna cifra deja de cuadrar con el motor. `estimados_motor.json` es lo
    que regresó la ruta real estimate-quote del core-api con un catálogo sembrado; core-api
    test_30_preguntas_de_precio_salen_del_motor lo compara con pricing.py en cada corrida."""
    from pathlib import Path
    cases = json.loads((Path(__file__).parent / "estimados_motor.json").read_text(encoding="utf-8"))
    assert [c["question"] for c in cases] == PRECIO and all(bot.PRICE.search(q) for q in PRECIO)
    commercial.respond("t", PHONE, "Ana", "Boda de 250 personas", None, {}, TODAY)  # el lead ya tiene invitados
    for case in cases:
        est = core["estimate"] = case["estimate"]
        outs, _, _, handoff = commercial.respond("t", PHONE, "Ana", case["question"], None, {"greeted": True}, TODAY)
        reply = outs[0].text
        if not est["ok"]:  # sin insumo reconocido no hay cifra: el asesor manda la cotización
            assert reply == bot.QUOTE and commercial.figures_ok(reply, set()), case["question"]
            continue
        allowed = {est["total"], est["deposit"], est["subtotal"], *[i["total"] for i in est["items"]]}
        assert not handoff and commercial.figures_ok(reply, allowed), case["question"]
        assert commercial.money(est["total"]) in reply and commercial.money(est["deposit"]) in reply, case["question"]
        assert not commercial.figures_ok(reply, allowed - {est["total"]}), case["question"]  # la cifra sí se revisó


def test_la_cifra_inventada_a_proposito_se_atrapa(core, monkeypatch):
    core["estimate"] = ESTIMATE
    commercial.respond("t", PHONE, "Ana", "Boda de 250 personas", None, {}, TODAY)
    real = commercial.money
    monkeypatch.setattr(commercial, "money", lambda v: "$19,999.00 MXN" if v == ESTIMATE["total"] else real(v))  # la cifra inventada
    outs, _, _, handoff = commercial.respond("t", PHONE, "Ana", "¿Cuánto cuesta la silla tiffany?", None, {"greeted": True}, TODAY)
    assert handoff and outs[0].text == bot.QUOTE and "19,999" not in outs[0].text
    assert core["tool_calls"][-1] == "handoff"


def test_asesor_por_palabras_y_frases_de_la_suite():
    """MrM 20/11/2026: "somos 250 personas" y "presupuesto 400 mil" no piden asesor; ninguna de las 50 frases del RAG tampoco."""
    import json
    from pathlib import Path
    suite = json.loads((Path(__file__).resolve().parents[1] / "eval" / "rag_suite.json").read_text(encoding="utf-8"))
    wrong = [f["texto"] for f in suite["asesor"] if bool(commercial.ASESOR.search(f["texto"])) != f["pasa_a_asesor"]]
    assert wrong == []
    assert [f["texto"] for f in suite["frases"] if commercial.ASESOR.search(f["texto"])] == []
    assert {"somos 250 personas", "presupuesto 400 mil"} <= {f["texto"] for f in suite["asesor"] if not f["pasa_a_asesor"]}


def test_figures_ok():
    assert commercial.figures_ok("Total $24,650.00 MXN y anticipo $7,395 MXN", ALLOWED)
    assert not commercial.figures_ok("Total $24,651.00 MXN", ALLOWED)
    assert commercial.figures_ok("Sin cifras", set())


def test_figures_ok_atrapa_montos_sin_signo():
    """Guardarrail 2 (PLAN §6): una cantidad de dinero sin "$" también se busca en lo que regresó el motor."""
    assert not commercial.figures_ok("El total es de 19,999 MXN", ALLOWED)
    assert not commercial.figures_ok("Te sale en unos 20 mil pesos", ALLOWED)
    assert not commercial.figures_ok("Son 1.5 millones de pesos", ALLOWED)
    assert commercial.figures_ok("Total 24,650.00 MXN; anticipo 7,395 pesos", ALLOWED)
    assert commercial.figures_ok("Con 250 invitados, el anticipo (30 %) el sábado 20/03/2027", ALLOWED)


def test_pedir_un_asesor_pasa_la_conversacion_a_humano_y_el_bot_calla(client, channel, queue, core):
    _say(client, channel, queue, "Hola")
    assert "asesor" in _say(client, channel, queue, "Quiero hablar con un asesor")["text"]["body"]
    with engine.connect() as conn:
        assert conn.execute(select(contacts.c.mode)).scalar() == "HUMAN"
        before = conn.execute(select(messages.c.id).where(messages.c.direction == "OUT")).all()
    _say(client, channel, queue, "¿siguen ahí?")
    with engine.connect() as conn:
        assert conn.execute(select(messages.c.id).where(messages.c.direction == "OUT")).all() == before
    assert "handoff" in core["tool_calls"]


def test_pedir_asesor_en_el_primer_mensaje_avisa_que_atiende_una_persona(client, channel, queue, core):
    """Si el primer mensaje de un teléfono nuevo pide asesor, no sale el saludo comercial: sale el aviso y el modo es HUMAN."""
    out = _say(client, channel, queue, "Quiero hablar con un asesor")["text"]["body"]
    assert "te atiende una persona de Salón Studio" in out
    assert "asistente virtual" not in out and "presupuesto" not in out
    with engine.connect() as conn:
        assert conn.execute(select(contacts.c.mode)).scalar() == "HUMAN"


# ---------- envíos del portal (/internal/jobs) ----------
def _job(channel, **extra) -> dict:
    return {"kind": "COMMERCIAL", "tenant_id": str(channel["tenant_id"]), "phone": PHONE, "lead_id": str(uuid.uuid4()), **extra}


def _body(out: dict) -> dict:
    with engine.connect() as conn:
        return conn.execute(select(messages.c.body).where(messages.c.id == uuid.UUID(out["message_id"]))).scalar()


def test_a05_render_como_imagen_con_leyenda_y_cuenta_en_el_consumo(client, channel, queue, core):
    _say(client, channel, queue, "Hola")  # abre la ventana de 24 h
    before = core["authorized"]
    out = outbound.run(_job(channel, action="SEND_IMAGE", url="https://s3.example/render.jpg",
                            caption="Representación ilustrativa generada con IA"))
    body = _body(out)
    assert body["type"] == "image" and body["image"]["link"] == "https://s3.example/render.jpg"
    assert body["image"]["caption"] == "Representación ilustrativa generada con IA"
    assert core["authorized"] == before + 1  # cada envío cuenta contra max_whatsapp_month


def test_a06_cotizacion_como_documento(client, channel, queue, core):
    _say(client, channel, queue, "Hola")
    before = core["authorized"]
    out = outbound.run(_job(channel, action="SEND_DOCUMENT", quotation_id=str(uuid.uuid4()), filename="COT-0007.pdf", caption="Tu propuesta"))
    assert _body(out)["type"] == "document" and _body(out)["document"] == {"filename": "COT-0007.pdf", "caption": "Tu propuesta"}
    assert core["authorized"] == before + 1  # S10-5c: el documento también cuenta 1


def test_fuera_de_la_ventana_el_texto_se_rechaza_y_la_plantilla_sale(client, channel, queue, core):
    _say(client, channel, queue, "Hola")
    with engine.begin() as conn:
        conn.execute(update(contacts).values(last_inbound_at=datetime.now(timezone.utc) - timedelta(hours=30)))
    with pytest.raises(HTTPException) as e:
        outbound.run(_job(channel, action="SEND_TEXT", text="Hola de nuevo"))
    assert e.value.status_code == 409 and e.value.detail["code"] == "WINDOW_CLOSED"
    out = outbound.run(_job(channel, action="SEND_TEXT", text="Tu acceso: https://x", template="hello_world"))
    assert _body(out)["template"]["name"] == "hello_world"


def test_limite_del_plan_regresa_429(client, channel, queue, core):
    _say(client, channel, queue, "Hola")
    core["blocked"] = "QUOTA_EXCEEDED"
    with pytest.raises(HTTPException) as e:
        outbound.run(_job(channel, action="SEND_TEXT", text="hola"))
    assert e.value.status_code == 429 and e.value.detail["code"] == "QUOTA_EXCEEDED"


def test_sin_numero_activo_no_hay_envio(core):
    with pytest.raises(HTTPException) as e:
        outbound.run(_job(make_channel(enabled=False), action="SEND_TEXT", text="hola"))
    assert e.value.detail["code"] == "NO_CHANNEL"


def test_el_enlace_del_anfitrion_no_queda_guardado_y_el_vendedor_queda_como_agent():
    from app import providers
    body = {"type": "text", "text": {"body": "Entra: https://x.example/anfitrion/acceso/AbC_12-x9 y listo"}}
    assert providers.redact(body)["text"]["body"] == "Entra: https://x.example/anfitrion/acceso/••• y listo"
    assert body["text"]["body"].endswith("AbC_12-x9 y listo")  # lo que sale a Meta no cambia


def test_envio_del_portal_queda_como_agent_y_el_bot_como_bot(client, channel, queue, core):
    _say(client, channel, queue, "Hola")
    agent = uuid.uuid4()
    out = outbound.run(_job(channel, action="SEND_TEXT", text="Soy tu asesora", agent_user_id=str(agent)))
    with engine.connect() as conn:
        row = conn.execute(select(messages.c.sender, messages.c.agent_user_id).where(messages.c.id == uuid.UUID(out["message_id"]))).one()
        senders = set(conn.execute(select(messages.c.direction, messages.c.sender)).all())
    assert (row.sender, row.agent_user_id) == ("AGENT", agent)
    assert ("IN", "CONTACT") in senders and ("OUT", "BOT") in senders  # el saludo del bot
    with pytest.raises(HTTPException):
        outbound.run(_job(channel, action="SEND_TEXT", text="x", agent_user_id="no-es-uuid"))


def test_embedding_falso_acerca_las_preguntas_de_aforo_al_dato():
    from app.llm import fake_embed

    def cos(a, b):
        return sum(x * y for x, y in zip(a, b)) / ((sum(x * x for x in a) * sum(y * y for y in b)) ** 0.5)

    aforo, menu, pregunta = fake_embed(["Aforo del Salón Gran Imperial: 300 personas", "Menú de tres tiempos",
                                        "¿Cuántas personas caben en el salón?"])
    assert cos(pregunta, aforo) > 0.5 > cos(pregunta, menu)
