"""C01 · frases que el bot leía mal al calificar (#81, #86) y ofertas que se perdían (#73, #83) · Operativo §2.1, SRS §4 LEADS."""
import random
from datetime import date

import httpx
import pytest
from sqlalchemy import select

from app import bot, commercial, core_client, providers, tools, worker
from app.db import contacts, engine, messages
from tests.test_bot_fecha_y_cupo import lead, turn  # noqa: F401
from tests.test_sprint10 import _say

TODAY = date(2026, 12, 21)
HELD = {"greeted": True, "checked": "2027-03-20", "held": "2027-03-20"}


@pytest.mark.parametrize("text,guests", [
    ("somos como 180", 180), ("seríamos como unos 200", 200), ("220 aprox", 220), ("unas 220 aprox.", 220), ("220 aproximadamente", 220), ("unos 180 min", 180),
    ("unos 100 niños y 100 adultos", 200), ("100 niños y 100 adultos", 200), ("somos 100 adultos y 50 niños", 150), ("somos 250, 200 adultos y 50 niños", 250),
    ("180 adultos", 180), ("250, invitados", 250), ("Boda\n20 de marzo de 2027\n250\n400 mil", 250), ("boda, 20 de marzo de 2027, 250, 400 mil", 250),
    ("60 mesas de 10 personas", 600), ("60 mesas de 10", 600), ("20 mesas de 10 y somos 180", 180), ("¿caben 600?", 600), ("unos 200 a 800 por persona", 200),
    ("2027", None), ("unos 800 por persona", None), ("20 personas más por favor", None), ("20 niños", None), ("mesas de 10 personas", None),
    ("mi correo es ana85@gmail.com", None), ("en 2 semanas te confirmo", None), ("Boda\n18:00\n2027\nBenito Juárez 45", None)])
def test_invitados_cuando_el_bot_los_pregunto(text, guests):
    assert commercial.extract(text, TODAY).get("guest_count") == guests


@pytest.mark.parametrize("seed", range(4))
def test_las_frases_nuevas_en_mensajes_completos(seed):
    rnd = random.Random(seed)
    guests = ["somos como 180", "somos 180 aprox", "180 adultos", "130 adultos y 50 niños", "50 niños y 130 adultos", "seríamos unos 180", "180 invitados aprox"]
    others = ["me caso", "20 de marzo de 2027", "20 o 27 de marzo", "de 5 a 11", "18:00 a 23:00", "a las 18", "7 pm", "844 123 4567", "ana85@gmail.com", "presupuesto 400 mil",
              "$400,000", "350 pesos por persona", "18 mesas", "18 mesas de 10", "10 meseros", "20 minutos de show", "gracias"]
    for _ in range(500):
        parts = [rnd.choice(guests), *rnd.sample(others, rnd.randint(1, 5))]
        rnd.shuffle(parts)
        text = rnd.choice([", ", "\n", "\n- ", " - ", ". ", "; ", " / "]).join(parts)
        assert commercial.extract(text, TODAY).get("guest_count") == 180, text


@pytest.mark.parametrize("text,guests", [
    ("somos como 180", 180), ("100 niños y 100 adultos", 200), ("180 adultos", None), ("¿caben 600?", None), ("60 mesas de 10 personas", None),
    ("20 personas más por favor", None), ("boda, 250, gracias", None), ("unos 180 min", None)])
def test_invitados_que_ya_se_saben(text, guests):
    assert commercial.extract(text, TODAY, wants=()).get("guest_count") == guests


@pytest.mark.parametrize("text,kind,corrects", [
    ("me caso el 15 de mayo", "BODA", False), ("no queremos boda, queremos xv años", "XV_ANOS", True), ("no es boda es xv años", "XV_ANOS", True),
    ("boda no, xv años", "XV_ANOS", True), ("era boda pero ahora son xv años", "XV_ANOS", True), ("en ese caso el 15 de mayo", None, False),
    ("¿son una empresa seria?", None, False), ("busco una empresa de banquetes", None, False), ("posada para mi empresa", "CORPORATIVO", False), ("evento empresarial", "CORPORATIVO", False)])
def test_tipo_de_evento_que_se_corrige(text, kind, corrects):
    got = commercial.extract(text, TODAY)
    assert (got.get("event_type"), got.get("corrects_type", False)) == (kind, corrects)


def test_la_correccion_llega_al_core(monkeypatch, lead):  # noqa: F811
    seen, find = [], tools.find_or_create_lead
    monkeypatch.setattr(tools, "find_or_create_lead", lambda *a, **k: seen.append(k) or find(*a, **k))
    turn("no queremos boda, queremos xv años", dict(HELD))
    assert (seen[0]["event_type"], seen[0]["corrects_type"]) == ("XV_ANOS", True)


@pytest.mark.parametrize("text,when", [
    ("en vez del 20 de marzo sería el 27 de marzo", "2027-03-27"), ("en vez del 20 de marzo son el 27 de marzo", "2027-03-27"),
    ("el 20 o 27 de marzo", "2027-03-20"), ("el 20 o el 27 de marzo", "2027-03-20"), ("20 de marzo o 27 de marzo", "2027-03-20")])
def test_fecha_corregida_o_con_dos_opciones(text, when):
    assert commercial.extract(text, TODAY)["tentative_date"] == when


def test_de_dos_fechas_ofrece_la_que_este_libre(lead, monkeypatch):  # noqa: F811
    check = tools.check_availability
    monkeypatch.setattr(tools, "check_availability", lambda t, day, *a: check(t, day, *a) | ({"free": []} if day == "2027-03-20" else {}))
    out, state, _ = turn("el 20 o 27 de marzo", {})
    assert "27/03/2027" in out.text and "20/03/2027" in out.text and state["offer"]["date"] == "2027-03-27" and lead["tentative_date"] == "2027-03-27"


def test_si_la_primera_esta_libre_menciona_la_segunda(lead):  # noqa: F811
    out, state, _ = turn("el 20 o 27 de marzo", {})
    assert state["offer"]["date"] == "2027-03-20" and "27/03/2027" in out.text


@pytest.mark.parametrize("text", ["ya me mandas la cotizacion?", "¿cuándo me mandan la cotización?", "mándame la cotización", "¿ya está lista mi cotización?"])
def test_pedir_la_cotizacion_es_pregunta_de_precio(text):
    assert bot.PRICE.search(text)


@pytest.mark.parametrize("text", ["mi correo es ana85@gmail.com", "en 2 semanas te confirmo", "te marco a las 5", "mi cel es 81 1234 5678"])
def test_una_cifra_que_no_es_de_invitados_no_los_vuelve_a_pedir(lead, text):  # noqa: F811
    lead.update(guest_count=None, missing=["invitados"])
    out, _, _ = turn(text, {"greeted": True, "asked": True, "checked": "2027-03-20", "wants": ["invitados"]})
    assert out.text == "RAG"


def test_veinte_mas_pregunta_el_total(lead):  # noqa: F811
    state = {**HELD, "checked": "2027-03-20"}
    out, state, _ = turn("20 personas más por favor", state)
    assert "250" in out.text and "en total" in out.text and lead["guest_count"] == 250
    turn("270", state)
    assert lead["guest_count"] == 270


def test_caben_600_sin_invitados_guardados_revisa_el_cupo(lead, monkeypatch):  # noqa: F811
    lead.update(guest_count=None, missing=["invitados"])
    find = tools.find_or_create_lead
    monkeypatch.setattr(tools, "find_or_create_lead", lambda *a, **k: {**find(*a, **k), "missing": [] if lead["guest_count"] else ["invitados"]})
    out, _, _ = turn("¿caben 600?", {"greeted": True, "asked": True, "wants": ["invitados"]})
    assert "500" in out.text and not out.buttons


# Con la fecha apartada
def test_pasar_del_cupo_del_recinto_apartado_avisa(lead, monkeypatch):  # noqa: F811
    monkeypatch.setattr(tools, "check_availability", lambda t, day, guests, lead_id: {
        "date": day, "free": [], "alternatives": [], "hold_hours": 48, "max_capacity": 500,
        "held": {"location_id": "L1", "name": "Salón Gran Imperial", "banquet_capacity": 500, "hold_hours": 40}})
    out, _, _ = turn("ahora somos 600 personas", dict(HELD))
    assert "Salón Gran Imperial" in out.text and "500" in out.text and "600" in out.text
    out, _, _ = turn("somos 300 personas", dict(HELD))
    assert out.text == "RAG"


@pytest.mark.parametrize("text", ["¿ya se liberó?", "¿sigue ocupada esa fecha?", "¿ya está disponible?", "¿tienen libre el 20 de marzo de 2027?"])
@pytest.mark.parametrize("state", [{"greeted": True, "checked": "2027-03-20"}, HELD, {"greeted": True, "checked": "2027-03-20", "offer": {"date": "2027-03-20", "locations": {}}}])
def test_una_fecha_que_se_libero_se_vuelve_a_revisar(lead, text, state):  # noqa: F811
    out, after, _ = turn(text, dict(state))
    assert "disponible" in out.text and out.buttons and after["offer"]["locations"]


def test_su_fecha_sigue_apartada(lead, monkeypatch):  # noqa: F811
    check = tools.check_availability
    monkeypatch.setattr(tools, "check_availability", lambda *a: check(*a) | {
        "held": {"location_id": "L1", "name": "Salón Gran Imperial", "banquet_capacity": 500, "hold_hours": 40}})
    out, state, _ = turn("¿sigue disponible mi fecha?", dict(HELD))
    assert "apartado" in out.text and "40 h" in out.text and not out.buttons and state["held"] == "2027-03-20"


# Apartar escribiendo
def _offer(*names):
    return {"greeted": True, "checked": "2027-03-20", "offer": {"date": "2027-03-20", "locations": {f"L{i}": n for i, n in enumerate(names)}}}


@pytest.mark.parametrize("text,names,held", [
    ("sí, apártala", ("Salón Gran Imperial",), "L0"), ("Sí por favor apártame la fecha", ("Salón Gran Imperial",), "L0"), ("va, resérvalo", ("Salón Gran Imperial",), "L0"),
    ("Salón Gran Imperial", ("Salón Gran Imperial", "Jardín Principal"), "L0"), ("el jardín principal por favor", ("Salón Gran Imperial", "Jardín Principal"), "L1"),
    ("aparta el jardín", ("Salón Gran Imperial", "Jardín Principal"), "L1"),
    ("sí, apártala", ("Salón Gran Imperial", "Jardín Principal"), "cuál"), ("no la apartes", ("Salón Gran Imperial",), None),
    ("¿qué pasa si la aparto?", ("Salón Gran Imperial",), None), ("¿el Salón Gran Imperial?", ("Salón Gran Imperial",), None), ("gracias", ("Salón Gran Imperial",), None)])
def test_apartar_escribiendo(lead, monkeypatch, text, names, held):  # noqa: F811
    calls = []
    monkeypatch.setattr(tools, "hold_date", lambda t, lead_id, day, loc: calls.append(loc) or {"location": "X", "date": day})
    out, state, _ = turn(text, _offer(*names))
    if held == "cuál":
        assert calls == [] and [b["id"] for b in out.buttons] == ["hold:L0:2027-03-20", "hold:L1:2027-03-20", "otra_fecha"] and state["offer"]
    else:
        assert calls == ([held] if held else [])


# Límite mensual (#83)
def test_la_oferta_que_no_salio_por_el_limite_se_vuelve_a_hacer(client, channel, queue, core, monkeypatch):
    authorize = core_client.authorize_send
    monkeypatch.setattr(core_client, "authorize_send", lambda *a, **k: (_ for _ in ()).throw(core_client.SendBlocked("límite")))
    with pytest.raises(AttributeError):  # no salió nada
        _say(client, channel, queue, "Boda de 250 personas el 20 de marzo 2027, presupuesto 400 mil")
    with engine.connect() as conn:
        assert conn.execute(select(contacts.c.state)).scalar() == {}
        row = conn.execute(select(messages).where(messages.c.direction == "IN")).one()
        assert row.status == "SKIPPED" and "before" not in row.body
    monkeypatch.setattr(core_client, "authorize_send", authorize)
    assert "20/03/2027" in _say(client, channel, queue, "hola, ¿siguen ahí?")["interactive"]["body"]["text"]


def test_el_limite_no_le_quita_la_conversacion_al_asesor(client, channel, queue, core, monkeypatch):
    monkeypatch.setattr(core_client, "authorize_send", lambda *a, **k: (_ for _ in ()).throw(core_client.SendBlocked("límite")))
    with pytest.raises(AttributeError):
        _say(client, channel, queue, "quiero hablar con un asesor")
    with engine.connect() as conn:
        assert conn.execute(select(contacts.c.mode)).scalar() == "HUMAN"


def test_a_quien_ya_tiene_evento_no_le_dice_que_su_fecha_esta_ocupada(lead, monkeypatch):  # noqa: F811
    lead.update(has_current_event=True, stage="WON")
    monkeypatch.setattr(tools, "check_availability", lambda *a: pytest.fail("su propio evento ocupa la fecha"))
    out, _, _ = turn("hola, ¿tienen estacionamiento?", {})
    assert out.text.endswith("RAG")


def test_si_hay_varios_conceptos_con_ese_nombre_pregunta_cual(lead, monkeypatch):  # noqa: F811
    monkeypatch.setattr(tools, "estimate_quote", lambda *a: {"ok": False, "choose": ["Barra libre nacional", "Barra libre internacional"]})
    out, _, handoff = turn("¿cuánto cuesta la barra libre?", dict(HELD))
    assert "Barra libre nacional, Barra libre internacional" in out.text and not handoff


@pytest.mark.parametrize("text", ["¿tienen valet disponible?", "¿la barra libre incluye tequila?", "¿qué pasa si cancelo?", "¿hay estacionamiento libre?"])
def test_disponible_de_otra_cosa_no_revisa_la_fecha(lead, text):  # noqa: F811
    out, _, _ = turn(text, {"greeted": True, "checked": "2027-03-20"})
    assert out.text == "RAG"


def test_decir_que_le_gusta_un_recinto_no_lo_aparta(lead, monkeypatch):  # noqa: F811
    monkeypatch.setattr(tools, "hold_date", lambda *a: pytest.fail("no pidió apartar"))
    for names in (("Salón Gran Imperial",), ("Salón Gran Imperial", "Jardín Principal")):
        turn("me gusta el Gran Imperial", _offer(*names))


@pytest.mark.parametrize("text,kind", [
    ("no me caso, es xv años de mi hija", "XV_ANOS"), ("Somos una empresa de logística y buscamos salón para nuestra posada", "CORPORATIVO"),
    ("Evento empresa 80 personas", "CORPORATIVO"), ("¿son una empresa seria?", None)])
def test_tipo_de_evento_de_quien_escribe(text, kind):
    assert commercial.extract(text, TODAY).get("event_type") == kind


def test_el_numero_de_la_calle_no_son_invitados():
    assert "guest_count" not in commercial.extract("mi dirección es Av. Juárez, 450, Puebla", TODAY)


def test_estacionamiento_disponible_ese_dia_no_vuelve_a_ofrecer_la_fecha(lead):  # noqa: F811
    out, _, _ = turn("¿hay estacionamiento disponible ese día?", {"greeted": True, "checked": "2027-03-20"})
    assert out.text == "RAG"


def test_cancelar_la_cotizacion_no_la_manda():
    assert not commercial.bot.PRICE.search("quiero cancelar la cotización")


def test_un_mensaje_viejo_que_muere_no_borra_la_oferta_que_si_leyo(client, channel, queue, core, monkeypatch):
    def no_network(*a):
        raise httpx.ConnectError("sin red")

    def state():
        with engine.connect() as conn:
            return conn.execute(select(contacts.c.state)).scalar()

    real = providers.SimulatorProvider.send
    monkeypatch.setattr(providers.SimulatorProvider, "send", no_network)
    with pytest.raises(AttributeError):
        _say(client, channel, queue, "Boda de 250 personas el 20 de marzo 2027, presupuesto 400 mil")
    with engine.connect() as conn:
        first = str(conn.execute(select(messages.c.id).where(messages.c.direction == "IN")).scalar())
    monkeypatch.setattr(providers.SimulatorProvider, "send", real)
    _say(client, channel, queue, "mejor el 27 de marzo de 2027")
    offer = state()["offer"]
    assert offer["date"] == "2027-03-27"
    monkeypatch.setattr(providers.SimulatorProvider, "send", no_network)
    for _ in range(worker.MAX_ATTEMPTS):
        worker.process(queue, first)
    with engine.connect() as conn:
        assert conn.execute(select(messages.c.status).where(messages.c.id == first)).scalar() == "DEAD"
    assert state()["offer"] == offer
