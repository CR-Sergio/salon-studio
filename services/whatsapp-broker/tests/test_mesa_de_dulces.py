"""Issue #20 · P-44: la mesa sale de GUESTS.table_id solo si preguntan por su mesa; lo demás va al RAG (Op §2.5)."""
import pytest

from app import guests_bot
from tests.test_sprint11 import ClassLLM

CTX = {"invitation_id": "inv", "guest": {"table_number": 3}, "event": {"id": "e"}, "location": {"id": "l"}}


def _ask(monkeypatch, text):
    model = ClassLLM("QUESTION")
    monkeypatch.setattr(guests_bot, "classifier_llm", lambda: model)
    seen = []

    def answer(tenant_id, question, scope=None, **kw):
        seen.append(question)
        return guests_bot.bot.Answer("Sí, habrá mesa de dulces.", "falso", "CPU", False, [], 1)

    out = guests_bot.on_text("t", "5530000101", text, CTX, answer=answer)
    return out[0].payload["text"]["body"], seen


@pytest.mark.parametrize("text", ["¿Va a haber mesa de dulces?", "¿Hay mesa de regalos?", "¿La mesa de postres tendrá chocolate?"])
def test_una_pregunta_de_otra_mesa_va_al_rag(monkeypatch, text):
    body, seen = _ask(monkeypatch, text)
    assert seen == [text] and body != "Te toca la mesa 3."


@pytest.mark.parametrize("text", ["¿En qué mesa me toca?", "¿Cuál es mi mesa?", "¿Qué mesa tengo?", "en que mesa estoy?"])
def test_preguntar_por_su_mesa_sale_del_dato(monkeypatch, text):
    body, seen = _ask(monkeypatch, text)
    assert seen == [] and body == "Te toca la mesa 3."
