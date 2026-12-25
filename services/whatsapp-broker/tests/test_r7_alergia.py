"""#118 · Una alergia avisada junto con otra cosa en el mismo mensaje se guarda, y se contestan las dos (Op §2.4, §3.3; Q8)."""
import pytest

from app import bot, core_client, guests_bot, llm
from tests.test_sprint11 import ClassLLM, guest_core, say

CHAIR = ("HIGH_CHAIR", None)


@pytest.fixture
def answers(monkeypatch):
    monkeypatch.setattr(guests_bot.bot, "answer", lambda *a, **k: bot.Answer("Sí hay opción.", "falso", "CPU", False, [], 1))


def run(client, channel, queue, core, monkeypatch, text, model):
    state = guest_core(core, monkeypatch)
    monkeypatch.setattr(guests_bot, "classifier_llm", lambda: model)
    out = [m["text"]["body"] for m in say(client, channel, queue, text)]
    return state["notes"], out


@pytest.mark.parametrize("model", [None, ClassLLM("HIGH_CHAIR"), ClassLLM("ALLERGY", "alergia a mariscos"), llm.FakeLLM()])
def test_alergia_y_silla_se_guardan_las_dos(client, channel, queue, core, monkeypatch, answers, model):
    notes, out = run(client, channel, queue, core, monkeypatch, "soy alérgico a los mariscos y necesitamos silla para bebé", model)
    assert sorted(k for k, _ in notes) == ["ALLERGY", "HIGH_CHAIR"]
    assert "maris" in dict(notes)["ALLERGY"] and "silla para bebé" in " ".join(out)


@pytest.mark.parametrize("model", [None, ClassLLM("QUESTION"), ClassLLM("ALLERGY", "alergia a nueces")])
@pytest.mark.parametrize("text", [
    "Soy alérgica a las nueces, ¿hay opción sin nueces?",
    "¿Hay opción sin nueces? Mi hija es alérgica a las nueces",
    "soy alergica a las nueces hay opcion sin nueces?",
])
def test_alergia_y_duda_se_guarda_y_se_contesta(client, channel, queue, core, monkeypatch, answers, model, text):
    notes, out = run(client, channel, queue, core, monkeypatch, text, model)
    assert [k for k, _ in notes] == ["ALLERGY"] and "nueces" in notes[0][1]
    assert out[0].startswith("Anoté: ") and out[1] == "Sí hay opción."


def test_alergia_con_la_pregunta_de_su_mesa(client, channel, queue, core, monkeypatch):
    notes, out = run(client, channel, queue, core, monkeypatch, "Soy alérgico a la nuez. ¿Cuál es mi mesa?", ClassLLM("QUESTION"))
    assert [k for k, _ in notes] == ["ALLERGY"] and out[1] == "Te toca la mesa 8."


@pytest.mark.parametrize("model", [None, ClassLLM("QUESTION")])
@pytest.mark.parametrize("text", [
    "¿Tienen menú para alérgicos?",
    "tienen menu para alergicos",
    "Hola, ¿qué pasa con las alergias?",
    "¿Hay algo para quien es alérgico?",
])
def test_una_pregunta_que_solo_menciona_alergias_no_se_guarda(client, channel, queue, core, monkeypatch, answers, model, text):
    notes, _ = run(client, channel, queue, core, monkeypatch, text, model)
    assert notes == []


def test_decir_que_no_tiene_alergias_no_guarda_una(client, channel, queue, core, monkeypatch):
    notes, _ = run(client, channel, queue, core, monkeypatch, "Gracias, no tenemos alergias", ClassLLM("OTHER"))
    assert notes == []


def test_si_la_duda_falla_la_alergia_queda_guardada_una_sola_vez(client, channel, queue, core, monkeypatch):
    def broken(*a, **k):
        raise RuntimeError("sin modelo")

    monkeypatch.setattr(guests_bot.bot, "answer", broken)
    notes, out = run(client, channel, queue, core, monkeypatch, "Soy alérgica a las nueces, ¿hay opción sin nueces?", ClassLLM("QUESTION"))
    assert [k for k, _ in notes] == ["ALLERGY"] and out[1] == guests_bot.NO_DATA
