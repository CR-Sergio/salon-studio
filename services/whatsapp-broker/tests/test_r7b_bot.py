"""Lo que quedó de #116, #117, #118 y #120: en la duda la alergia se guarda (Op §2.4, §3.3; Q8), el «sí» a «¿Te lo aparto?», la visita que
se perdía al pasar a un asesor (Op §2.1; PLAN_FASE3 §3), una imagen sin su objeto y el «failed» que llega antes de guardar el mensaje."""
import itertools
import json
import re
import unicodedata

import pytest
from sqlalchemy import select

from app import core_client, guest_notes, guests_bot, outbound, providers, tools
from app.bot import Answer
from app.db import engine, messages
from tests.conftest import payload, sign
from tests.test_r7_bot_si import FREE, _two_offers, turn
from tests.test_r7_bot_si import core as sales  # noqa: F401
from tests.test_r7_invitaciones import failures, invitations_job, meta_status  # noqa: F401
from tests.test_sprint11 import INV, ClassLLM, approve, guest_core, say

REAL = """No tengo alergias, solo a los cacahuates
No tengo alergias, excepto a la nuez
No tenemos alergias más que a los mariscos
No soy alérgico pero mi esposa sí, a los mariscos
Sin alergias, solo mi hijo a la nuez
No hay alergias salvo la de mi hija a la nuez
No tengo alergias graves, solo a la fresa
Tienen que saber que Sofía es alérgica a la nuez
Hay algo importante: Sofía es alérgica a la nuez
hay algo que avisar Sofía es alérgica a la nuez
Ofrecen mariscos y Sofía es alérgica
Yo no tengo alergia, él sí
Yo no soy alérgica. Mi suegra al camarón.
No tengo alergias, bueno sí, al huevo
No soy alérgico a nada, nada más al kiwi
No, soy alérgico
no 😅 soy alérgico
No ¿verdad? Soy alérgico
No tengo solo una alergia, son tres
Ninguna alergia aparte del polen
Nadie es alérgico más que Tomás
No tengo alergias ni intolerancias, salvo la lactosa
No tengo alergias pero soy celiaca
No soy celíaca, soy intolerante a la lactosa
Es alérgico, hay opción?
tienen alergia, hay menú?
tiene alergia hay opcion
Hay alérgicos, ¿tienen menú?
¿Tienen menú para alérgicos? Yo soy
¿Tienen opción para Sofía, que es alérgica al gluten?
¿Tienen menú para alérgicos al cacahuate?
Hay menú para alérgicos? mi papá no puede comer lácteos
¿Tienen menú para alérgicos. Mi hija es alérgica
No tengo alergias, ¿pueden quitarle la nuez al plato de mi hija?
Cómo soy alérgica al huevo, no comeré pastel
Que Sofía es alérgica a la soya, porfa
Dónde aviso que Leo es alérgico al látex
Menú para alérgicos por favor
Alergia: penicilina
Alérgica
Somos 4 y uno es alérgico al trigo
Mi mamá tiene alergia a la nuez, ¿habrá opción?
¿Me ayudan? la abuela es alérgica al gluten""".split("\n") + ["No\nsoy alérgico"]
NONE = """No tengo ninguna alergia
No, no tengo alergias. ¡Gracias!
Hola, buenas tardes. No tenemos alergias, muchas gracias 😊
Yo no soy alérgica a nada, gracias
No somos alérgicos a ningún alimento
No tengo alergias que yo sepa
Sin alergias ni intolerancias
No tengo alergias alimentarias, saludos
Nadie tiene alergias, gracias
En mi familia no hay alergias
Nadie de mi familia es alérgico
Ninguna alergia, nos vemos ahí
Sí, confirmo mi asistencia, no tengo alergias
No tengo alergias, ¿a qué hora es la misa?
No tengo alergias, pero necesito una silla para bebé
¿Hay opciones para personas con alergias?
Buenas, ¿tienen platillos especiales para quienes son alérgicos?
hola tienen opciones para alergicos
¿Qué hacen con los alérgicos en el banquete?
¿Manejan menú para alergias alimentarias?
¿El menú es apto para alérgicos?
Quisiera saber si hay menú para alérgicos""".split("\n")


@pytest.mark.parametrize("text", REAL)
def test_en_la_duda_la_alergia_se_guarda(text):
    assert guest_notes.also(text)[0]


@pytest.mark.parametrize("text", NONE)
def test_negarlas_o_preguntar_en_general_no_guarda_una(text):
    assert guest_notes.also(text)[0] is None
    assert guest_notes.keywords(text).kind != guest_notes.NoteKind.ALLERGY


def _before(text: str) -> bool:
    """Las palabras clave de 0f6258c: si daban ALLERGY."""
    plain = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode().strip()
    return not ("?" in text or re.search(r"^(?:¿|\s)*(?:que|donde|cuando|como|cual|cuales|a que hora)\b|\b(?:silla|bebe|periquera)\b", plain)) \
        and bool(re.search(r"\b(?:alergic[oa]s?|alergias?|no puede comer)\b", plain))


def test_ninguna_alergia_que_se_guardaba_se_pierde():
    openings = ["", "Hola, ", "Tienen que saber: ", "Hay algo importante, ", "Ofrecen mariscos y ", "Manejan nuez, ", "Sí, confirmo. ", "gracias ", "Oigan "]
    denials = ["", "no tengo alergias, ", "no soy alérgico, ", "sin alergias, ", "nadie es alérgico, ", "no hay alergias ", "ninguna alergia ", "no tengo alergia a nada "]
    who = ["soy alérgica", "Sofía es alérgica", "mi hijo tiene alergia", "somos alérgicos", "mi abuela no puede comer", "tengo alergias"]
    exceptions = ["solo a", "excepto a", "salvo a", "más que a", "pero mi esposa sí, a", "pero él sí, a", "nada más a", "menos a", "aunque mi tío a", "quitando"]
    ends = [" la nuez", " los mariscos, gracias", " lácteos. ¡Nos vemos ahí!", " eso"]
    told = [o + d + w + e for o, d, w, e in itertools.product(openings, denials, who, ends)]
    told += [o + d + x + e for o, d, x, e in itertools.product(openings, denials[1:], exceptions, ends)]
    told += [t for t in REAL if _before(t)]
    assert len(told) > 3000 and all(map(_before, told))
    assert [t for t in told if not guest_notes.also(t)[0]] == []


@pytest.mark.parametrize("text", ["Muchísimas gracias por la invitación, qué emoción acompañarlos en un día tan especial para toda la familia. "
                                  "No tengo alergias, solo a los cacahuates",
                                  "¿Tienen menú para alérgicos? " + "Les cuento que llegamos desde Monterrey el viernes por la noche. " * 3 + "Sofía es alérgica a los cacahuates"])
def test_el_recorte_a_120_conserva_a_que_es_la_alergia(text):
    saved, _ = guest_notes.also(text)
    assert "cacahuates" in saved and len(saved) <= 120


@pytest.mark.parametrize("model", [None, ClassLLM("OTHER"), ClassLLM("QUESTION"), ClassLLM(fail=True)])
@pytest.mark.parametrize("text", ["No tengo alergias, solo a los cacahuates", "Tienen que saber que Sofía es alérgica a la nuez"])
def test_la_nota_llega_al_core(client, channel, queue, core, monkeypatch, text, model):
    state = guest_core(core, monkeypatch)
    monkeypatch.setattr(guests_bot, "classifier_llm", lambda: model)
    monkeypatch.setattr(guests_bot.bot, "answer", lambda *a, **k: Answer("Claro.", "falso", "CPU", False, [], 1))
    out = say(client, channel, queue, text)
    assert state["notes"] == [("ALLERGY", text)] and out[0]["text"]["body"] == f"Anoté: {text}"


# ---------- «¿Te lo aparto?» ----------
@pytest.mark.parametrize("text", ["sí", "Sí, por favor", "claro que sí", "va", "sí, ese"])
def test_el_si_a_te_lo_aparto_aparta(sales, text):  # noqa: F811
    old, _, state = _two_offers()
    out, state, _ = turn("Apartar Jardín Principal", state, old)
    assert out.text.endswith("¿Te lo aparto?")
    out, _, _ = turn(text, state)
    assert sales["hold"] == [("2027-04-17", "L1")] and "17/04/2027" in out.text


def test_el_si_con_dos_recintos_pide_elegir(sales, monkeypatch):  # noqa: F811
    monkeypatch.setattr("tests.test_r7_bot_si.FREE", [*FREE, {"location_id": "L2", "name": "Salón Imperial", "banquet_capacity": 500}])
    old, _, state = _two_offers()
    _, state, _ = turn("Apartar Jardín Principal", state, old)
    for _ in range(2):
        out, state, _ = turn("sí", state)
        assert sales["hold"] == [] and [b["id"] for b in out.buttons[:2]] == ["hold:L1:2027-04-17", "hold:L2:2027-04-17"]
    turn("Salón Imperial", state)
    assert sales["hold"] == [("2027-04-17", "L2")]


@pytest.mark.parametrize("text", ["no", "¿aceptan perros?"])
def test_lo_que_no_es_un_si_no_aparta_ni_deja_la_pregunta_abierta(sales, text):  # noqa: F811
    old, _, state = _two_offers()
    _, state, _ = turn("Apartar Jardín Principal", state, old)
    _, state, _ = turn(text, state)
    turn("sí", state)
    assert sales["hold"] == []


# ---------- la visita al pasar a un asesor ----------
@pytest.mark.parametrize("text,when", [
    ("¿aceptan perros? me gustaría visitarlos el sábado a las 11", "sábado 26/12/2026 a las 11:00"),
    ("quiero visitar el salón el 9 de enero a las 11:00, ¿aceptan perros?", "sábado 09/01/2027 a las 11:00"),
    ("quiero visitar el salón el sábado a las 11, ¿me comunicas con un asesor?", "sábado 26/12/2026 a las 11:00"),
])
def test_la_visita_pedida_llega_al_asesor(sales, monkeypatch, text, when):  # noqa: F811
    monkeypatch.setattr(tools, "book_appointment", lambda *a: pytest.fail("la confirma el asesor"))
    out, _, handoff = turn(text, {"greeted": True, "offered_advisor": True})
    assert handoff and len(sales["handoff"]) == 1
    assert when in sales["handoff"][0] and when in out.text


def test_sin_visita_el_pase_no_la_menciona(sales):  # noqa: F811
    out, _, handoff = turn("¿aceptan perros?", {"greeted": True, "offered_advisor": True})
    assert handoff and "visita" not in out.text + sales["handoff"][0]


# ---------- webhook ----------
@pytest.mark.parametrize("kind", ["image", "video", "document"])
@pytest.mark.parametrize("null", [False, True])
def test_un_archivo_sin_su_objeto_no_da_500(client, channel, queue, core, kind, null):
    data = json.loads(payload(channel))
    msg = data["entry"][0]["changes"][0]["value"]["messages"][0]
    del msg["text"]
    msg.update({"type": kind, **({kind: None} if null else {})})
    raw = json.dumps(data).encode()
    assert client.post("/api/v1/webhooks/whatsapp", content=raw, headers={"X-Hub-Signature-256": sign(channel, raw)}).status_code == 200
    with engine.connect() as conn:
        assert conn.scalar(select(messages.c.kind)) == kind


def _fails_before_saving(client, channel, monkeypatch):
    simulator = providers.PROVIDERS["SIMULATOR"]
    send = simulator.send

    def fast(*args):
        pid = send(*args)
        assert meta_status(client, channel, pid, "failed").status_code == 200
        return pid

    monkeypatch.setattr(simulator, "send", fast)


def test_un_failed_antes_de_guardar_el_mensaje_llega_al_core(client, channel, failures, monkeypatch):  # noqa: F811
    approve(channel, "invitacion_evento")
    _fails_before_saving(client, channel, monkeypatch)
    outbound.send_guest_invitations(invitations_job(channel))
    with engine.connect() as conn:
        row = conn.execute(select(messages.c.provider_message_id, messages.c.status)).one()
    assert [(b["guest"], b["provider_message_id"]) for b in failures] == [({"invitation_id": INV, "purpose": "INVITATION"}, row.provider_message_id)]
    assert row.status == "FAILED"


def test_si_el_core_no_contesta_a_ese_aviso_el_mensaje_no_se_manda_dos_veces(client, channel, failures, monkeypatch):  # noqa: F811
    approve(channel, "invitacion_evento")
    _fails_before_saving(client, channel, monkeypatch)
    asked = []

    def down(*args):
        asked.append(args)
        raise RuntimeError("core caído")

    monkeypatch.setattr(core_client, "send_failed", down)
    outbound.send_guest_invitations(invitations_job(channel))
    with engine.connect() as conn:
        assert len(conn.execute(select(messages.c.id)).all()) == 1 and len(asked) == 1
