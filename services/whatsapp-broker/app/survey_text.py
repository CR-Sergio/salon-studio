"""C05 · ¿el texto que llega después de un mensaje de la encuesta es su comentario? (Q9, #72; DECISIONES). Pura: sin I/O."""
import re
from datetime import date
from typing import Literal

from app import commercial, guest_notes

Phase = Literal["RATING", "COMMENT", "DONE"]  # la manda el core-api con cada mensaje: falta calificar, se pidió el comentario, ya se agradeció

_ASK = (r"(?:quier[oe]|queremos|quisier[ao]n?|quisi[eé]ramos|necesit(?:o|amos)|ocup(?:o|amos)|me urge|(?:me|nos) gustar[ií]a|(?:me|nos) interesa"
        r"|pued[eo]n?|puedes|podr[ií]a[ns]?|busco|buscamos)")
_GLUE = (r"(?:\s+(?:me|nos|a|con|por favor|dar(?:me|nos)?|pasar(?:me|nos)?|mandar(?:me|nos)?|enviar(?:me|nos)?|compartir(?:me|nos)?|hacer|pedir|saber"
         r"|conocer|tener|ver|solicitar|un|una|unos|el|la|los|las|sus?|m[aá]s|otr[ao]|de))*\s+")
_PARTY = r"(?:boda|xv|quince\w*|fiesta|evento|bautizo|aniversario|graduaci[oó]n|cumplea[ñn]os|posada)"
# Pide algo de ventas. "podrían mejorar los precios" u "al apartar nos prometieron valet" solo lo mencionan: entre el verbo y lo que pide no cabe otra cosa
REQUEST = re.compile(
    rf"\b{_ASK}{_GLUE}(?:hablar|platicar|comunicar\w*|contactar\w*|marcar(?:me|nos)?|llamar(?:me|nos)?|asesora?|cotizar\w*|cotizaci[oó]n\w*|apartar\w*|reservar\w*"
    rf"|rentar\w*|contratar\w*|informes|informaci[oó]n|precios?|costos?|(?:(?:hacer|celebrar|festejar|organizar)\s+)?(?:(?:mis?|los|las?|una?|otr[ao])\s+)*{_PARTY})\b"
    r"|\b(?:cot[ií]z[ae](?:me|nos)|ll[aá]m(?:enme|ame|eme)|m[aá]rquenme|p[aá]s(?:a|e|en)me (?:con|a)|comun[ií]que?(?:n)?me|que me llamen)\b"
    r"|^\W*(?:un[a]?\s+)?(?:asesora?|informes|cotizaci[oó]n)(?:\s+(?:por\s*fa(?:vor)?|pls))?\W*$", re.IGNORECASE)
SALES = re.compile(r"\b(?:cotiza\w*|informes|precios?|cu[aá]nto (?:cuesta|vale|sale)|costos?|disponib\w+|tienen (?:libre|fecha|lugar)|apartar\w*|reservar\w*|rentar\w*|contratar\w*)\b",
                   re.IGNORECASE)
_QUESTION = re.compile(r"[?¿]|^\W*(?:a que hora|donde|cuando|cual(?:es)?)\b")
_HIGH_CHAIR = re.compile(r"\b(?:bebe|periquera)\b")
_ANSWER_WORDS = {"tentative_date": 6, "budget": 3}  # "el 12 de junio de 2027" contesta al bot de ventas; en una frase larga es parte de lo que cuentan


def _sales_data(text: str) -> bool:
    data = commercial.extract(text, date.today())
    dated = data.keys() & _ANSWER_WORDS.keys()
    words = len(text.split())
    return bool(dated) and ("?" in text or (len(data) > 1 and words <= 12) or any(words <= _ANSWER_WORDS[k] for k in dated))


def for_current_event(text: str) -> bool:
    """La alergia, la silla de bebé o la pregunta de quien también es invitado de un evento vigente."""
    plain = guest_notes._plain(text)
    return any(p.search(plain) for p in (_QUESTION, _HIGH_CHAIR, guest_notes.ALLERGY))


def is_comment(text: str, phase: Phase, human: bool) -> bool:
    """Con el comentario pedido solo lo pierde una petición clara de ventas. En las otras fases nadie lo pidió: ante la duda,
    la ruta de siempre."""
    if REQUEST.search(text):
        return False
    sales = bool(SALES.search(text)) or _sales_data(text)
    if phase == "COMMENT":
        return not ("?" in text and sales)
    return not (human or "?" in text or sales or commercial.ASESOR.search(text))
