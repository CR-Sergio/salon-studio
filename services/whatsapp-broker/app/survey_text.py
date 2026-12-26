"""C05 · ¿el texto que llega después de un mensaje de la encuesta es su comentario? (Q9, #72; DECISIONES). Pura: sin I/O."""
import re
from datetime import date
from typing import Literal

from app import commercial, guest_notes

Phase = Literal["RATING", "COMMENT", "DONE"]  # la manda el core-api con cada mensaje: falta calificar, se pidió el comentario, ya se agradeció

_I_WANT = (r"(?:quier[oe]|queremos|quisier[ao]|quisi[eé]ramos|necesit(?:o|amos)|ocup(?:o|amos)|me urge|(?:me|nos) gustar[ií]a|(?:me|nos) interesa"
           r"|interesad[oa]s? en|puedo|podemos|busc(?:o|amos))")
_CAN_YOU = r"(?:pued[eo]n?|puedes|podr[ií]a[ns]?)"
_GIVE = r"(?:d[aeé]|p[aá]s[ae]|m[aá]nd[ae]|env[ií][ae]|comp[aá]rt[ae])n?"
_GLUE = (r"(?:\s+(?:me|nos|a|con|en|para|por favor|porfa|dar(?:me|nos)?|pasar(?:me|nos)?|mandar(?:me|nos)?|enviar(?:me|nos)?|compartir(?:me|nos)?|hacer|celebrar"
         r"|festejar|organizar|pedir|saber|conocer|tener|ver|solicitar|un|una|unos|el|la|los|las|mis?|sus?|m[aá]s|otr[ao]|de|ah[ií]|aqu[ií]|con ustedes))*\s+")
_CONTACT = r"(?:hablar|platicar|comunicar\w*|contactar\w*|marcar(?:me|nos)?|llamar(?:me|nos)?|asesora?|ejecutiv[oa]|gerente)"
_QUOTE = r"(?:cotizar\w*|cotizaci[oó]n\w*|info|informes|informaci[oó]n|precios?|costos?|paquetes?)"
_BOOK = r"(?:apartar\w*|reservar\w*|rentar\w*|contratar\w*|agendar\w*|cita|(?:sal[oó]n|jard[ií]n)(?!\s+m[aá]s))"
_PARTY = r"(?:boda|xv|quince\w*|fiesta|evento|bautizo|aniversario|graduaci[oó]n|cumplea[ñn]os|posada)"
# Pide algo de ventas o a una persona. "podrían mejorar los precios" o "al apartar nos prometieron valet" solo lo mencionan:
# entre el verbo y lo que pide no cabe otra cosa, y "podrían contratar más meseros" no lo pide para sí
REQUEST = re.compile(
    rf"\b{_I_WANT}{_GLUE}(?:{_CONTACT}|{_QUOTE}|{_BOOK}|{_PARTY})\b"
    rf"|\b(?:me|nos)\s+(?:{_CAN_YOU}|{_GIVE}){_GLUE}(?:{_CONTACT}|{_QUOTE})\b|\bme pasas{_GLUE}{_QUOTE}\b"
    rf"|\b{_CAN_YOU}\s+(?:cotizar|marcar|llamar|contactar|comunicar)(?:me|nos)\b|\b{_GIVE}(?:me|nos){_GLUE}{_QUOTE}\b"
    r"|\b(?:cot[ií]z[ae](?:me|nos)|ll[aá]m(?:enme|ame|eme)|m[aá]rquenme|p[aá]s(?:a|e|en)me (?:con|a)|comun[ií]que?(?:n)?me|que me (?:llam|marq)u?en?)\b"
    rf"|^\W*(?:hola\W+)?(?:un[a]?\s+)?(?:asesora?|{_QUOTE})(?:\s+(?:por\s*fa(?:vor)?|pls|para\b.*))?\W*$"
    r"|^\W*(?:hola\W+)?(?:y\s+)?(?:en\s+)?(?:cu[aá]nto (?:cuesta|vale|sale|cobran)|qu[eé] precio|tienen (?:libre|fechas?|lugar|disponib\w+))\b", re.IGNORECASE)
SALES = re.compile(r"\b(?:cotiza\w*|informes|precios?|cu[aá]nto (?:cuesta|vale|sale)|costos?|disponib\w+|tienen (?:libre|fecha|lugar)|apartar\w*|reservar\w*|rentar\w*|contratar\w*)\b",
                   re.IGNORECASE)
# Después de las gracias solo se suma lo que claramente sigue la conversación: lo demás recibe respuesta en su ruta
_FOLLOW_UP = re.compile(r"^\W*(?:(?:muchas|mil|much[ií]simas)?\s*gracias|ok(?:ay)?|vale|va|sale|perfecto|igualmente|saludos|de nada|bendiciones)\b(?:\W+\w+){0,2}\W*$"
                        r"|^\W*(?:pero|y|e|ah|tambi[eé]n|adem[aá]s|solo|s[oó]lo|otra cosa|por cierto)\b|^\W*$", re.IGNORECASE)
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
    return any(p.search(plain) for p in (_QUESTION, _HIGH_CHAIR)) or guest_notes.also(text)[0] is not None


# Del invitado de un evento cancelado: habla de un evento propio, pregunta por el salón o quiere que lo atiendan. Más amplio
# que REQUEST: perder a un prospecto cuesta más que abrir uno de más
_OWN_EVENT = re.compile(
    rf"\b(?:paquetes?|promoci[oó]n\w*|cobran|rentan?|informaci[oó]n|info|anuncio|capacidad|me interesa|busc(?:o|amos|ando)|me caso|nos casamos|salones"
    rf"|cu[aá]nt[ao]s personas|\d+\s+(?:personas|invitados)|ubicad[oa]s|visita\w*|conocer|atiend[ae]n?|atender\w*|hablar con|(?:hacen|organizan)\s+\w+"
    rf"|(?:mis?|un[ao]?s?|otr[ao])\s+{_PARTY}|{_PARTY}\s+para)\b", re.IGNORECASE)
_CANCELLED = re.compile(r"\bcancel\w+", re.IGNORECASE)


def wants_sales(text: str) -> bool:
    """Lo que escribe el invitado de un evento cancelado es para el bot de ventas: pide cotizar, apartar o hablar con una persona."""
    if REQUEST.search(text) or commercial.ASESOR.search(text):
        return True
    if _CANCELLED.search(text):  # pregunta por el evento cancelado
        return False
    return bool(SALES.search(text) or _OWN_EVENT.search(text)) or _sales_data(text)


def is_comment(text: str, phase: Phase, human: bool) -> bool:
    """Con el comentario pedido solo lo pierde una petición clara de ventas. En las otras fases nadie lo pidió: ante la duda,
    la ruta de siempre."""
    if REQUEST.search(text):
        return False
    sales = bool(SALES.search(text)) or _sales_data(text)
    if phase == "COMMENT":
        return not ("?" in text and sales)
    if phase == "DONE" and not _FOLLOW_UP.search(text):
        return False
    return not (human or "?" in text or sales or commercial.ASESOR.search(text))
