"""C05 · la encuesta en 3 toques, forma B (SPRINT11B_DISENO §7.3; textos y botones aprobados en Q28). Pura: sin I/O.

El último toque de una pregunta gana. Cambiar una calificación contesta "Anotado." y no repite preguntas; el mismo toque
otra vez (el broker reintenta si WhatsApp falla) contesta lo mismo que la primera.
"""
import re
import uuid
from dataclasses import dataclass, replace
from typing import Literal, get_args

Question = Literal["salon", "banquet", "service"]  # las columnas de survey_responses
QUESTIONS: tuple[Question, ...] = get_args(Question)
ASK = {"salon": "¿Cómo calificas el *salón*?", "banquet": "¿Y el *banquete*?", "service": "¿Y la *atención* del personal?"}  # la primera vez, "salon" va en la plantilla encuesta_evento
SCORES = (("5 · Excelente", "5"), ("4 · Muy bien", "4"), ("1 a 3", "bajo"))
LOW_SCORES = (("3 · Regular", "3"), ("2 · Malo", "2"), ("1 · Muy malo", "1"))
LOW_TEXT = "¿Cuál le das?"
CHANGED_TEXT = "Anotado."
COMMENT_TEXT = "¡Gracias! ¿Algo que podamos mejorar? Escríbelo aquí (opcional)."
THANKS_TEXT = "¡Gracias por tu comentario! Lo compartimos con el equipo del salón."
COMMENT_MAX = 1000
_TAP = re.compile(r"^enc:([0-9a-f-]{36}):(salon|banquet|service):([1-5]|bajo)$")


@dataclass(frozen=True)
class SurveyTap:
    survey_id: uuid.UUID
    question: Question
    value: int | Literal["bajo"]


def parse_tap(button_id: str) -> SurveyTap:
    """`enc:<survey_id>:<pregunta>:<1-5 | bajo>`. Lanza ValueError."""
    m = _TAP.match(button_id or "")
    if not m:
        raise ValueError("No es un toque de la encuesta")
    return SurveyTap(uuid.UUID(m.group(1)), m.group(2), "bajo" if m.group(3) == "bajo" else int(m.group(3)))


@dataclass(frozen=True)
class SurveyRow:
    salon: int | None = None
    banquet: int | None = None
    service: int | None = None
    asks_comment: bool = True  # falso si ya comentó o pasaron las 24 h del comentario

    @property
    def pending(self) -> Question | None:
        return next((q for q in QUESTIONS if getattr(self, q) is None), None)


def _ask(survey_id: uuid.UUID, question: Question, text: str, options: tuple[tuple[str, str], ...]) -> dict:
    return {"text": text, "buttons": [{"id": f"enc:{survey_id}:{question}:{value}", "title": title} for title, value in options]}


def apply_tap(row: SurveyRow, tap: SurveyTap) -> tuple[SurveyRow, dict]:
    if tap.value == "bajo":
        return row, _ask(tap.survey_id, tap.question, LOW_TEXT, LOW_SCORES)
    new = replace(row, **{tap.question: tap.value})
    if getattr(row, tap.question) not in (None, tap.value):
        return new, {"text": CHANGED_TEXT}
    pending = new.pending
    if pending is None:
        return new, {"text": COMMENT_TEXT if row.asks_comment else CHANGED_TEXT}
    return new, _ask(tap.survey_id, pending, ASK[pending], SCORES)


def comment_reply(survey_id: uuid.UUID, row: SurveyRow) -> dict | None:
    """Un texto a media encuesta también es comentario: se agradece y se repite la pregunta que falta. Lo que agrega
    después de las gracias se guarda sin contestar."""
    pending = row.pending
    if pending is None:
        return {"text": THANKS_TEXT} if row.asks_comment else None
    return _ask(survey_id, pending, f"{THANKS_TEXT}\n{ASK[pending]}", SCORES)


def phase(row: SurveyRow) -> Literal["RATING", "COMMENT", "DONE"]:
    """Qué espera la encuesta después de este mensaje: el broker decide con ella si el texto que sigue es el comentario."""
    return "RATING" if row.pending else "COMMENT" if row.asks_comment else "DONE"
