"""Op §2.1 · la visita que pide el cliente: si la está pidiendo, qué día y a qué hora. Pura: sin I/O."""
import re
from datetime import date, time, timedelta

_PLACE = r"(?:sal[oó]n|lugar|recinto|jard[ií]n|instalaciones|espacio)"
_NOUN = r"(?:visita|cita|recorrido)"
_WANT = (r"(?:quier[oe]|queremos|quisier[ao]|quisi[eé]ramos|gustar[ií]a|puedo|podemos|podr[ií]a(?:mos)?|necesit(?:o|amos)|se puede|cu[aá]ndo|vamos a|me interesa)")
_ACTION = (rf"(?:visitar(?:los)?\b|(?:conocer|ver)\s+(?:el|la|las|su|sus|al)\s+{_PLACE}|(?:una?|mi|la)\s+{_NOUN}\b|{_NOUN}\b)")
_ASKS = re.compile(rf"\b{_WANT}\b[^.;?!\n]{{0,40}}\b{_ACTION}"
                   rf"|\b(?:agend\w+|program\w+|reagend\w+|apart\w+|hacer|sacar|cambi\w+)\s+(?:me\s+|nos\s+)?(?:una?|mi|la)\s+{_NOUN}\b"
                   rf"|\b(?:tienen?|hay)\s+(?:una?\s+)?{_NOUN}s?\b"
                   rf"|^\W*(?:hola\W+)?(?:una?\s+)?{_NOUN}\b(?!\s+(?:del?|que|fue|estuvo))", re.IGNORECASE)
_REFUSES = re.compile(rf"\b(?:no|ya no|cancel\w+)\b[^.,;?!\n]{{0,25}}\b(?:{_NOUN}|visitar)", re.IGNORECASE)

_WEEKDAYS = {d: i for i, d in enumerate(("lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"))}
_TOMORROW = re.compile(r"(?<!\bla )(?<!\bpasado )\bmanana\b")
_TIME = (re.compile(r"\b(?:a|tipo|como a) las? (\d{1,2})(?::(\d{2}))?(?!\d)\s*(am|pm|a\.\s?m|p\.\s?m|de la manana|de la tarde|de la noche)?"),
         re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.\s?m|p\.\s?m|de la manana|de la tarde|de la noche)\b"),
         re.compile(r"\b(\d{1,2}):(\d{2})\b(?:\s*(?:hrs?|horas))?()"))


def wants_visit(text: str) -> bool:
    return bool(_ASKS.search(text)) and not _REFUSES.search(text)


def relative_day(plain: str, today: date) -> date | None:
    """«hoy», «mañana», «pasado mañana» o el día de la semana que sigue. `plain` va en minúsculas y sin acentos."""
    if "pasado manana" in plain:
        return today + timedelta(days=2)
    if _TOMORROW.search(plain):
        return today + timedelta(days=1)
    if re.search(r"\bhoy\b", plain):
        return today
    for name, number in _WEEKDAYS.items():
        if re.search(rf"\b{name}\b", plain):
            return today + timedelta(days=(number - today.weekday() - 1) % 7 + 1)
    return None


def hour(plain: str) -> time | None:
    """Sin «am» ni «pm», de 1 a 7 es de la tarde: nadie visita un salón de madrugada, y la respuesta dice la hora completa."""
    if re.search(r"\b(?:al?|a el) medio\s?dia\b", plain):
        return time(12)
    for pattern in _TIME:
        if m := pattern.search(plain):
            h, minute, half = int(m[1]), int(m[2] or 0), (m[3] or "").replace(".", "").replace(" ", "")
            if h > 23 or minute > 59:
                return None
            if h <= 12 and half in ("pm", "delatarde", "delanoche"):
                h = h % 12 + 12
            elif half in ("am", "delamanana"):
                h %= 12
            elif not half and 1 <= h <= 7:
                h += 12
            return time(h, minute)
    return None
