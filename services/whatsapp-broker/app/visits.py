"""Op §2.1 · la visita que pide el cliente: si la está pidiendo, qué día y a qué hora. Pura: sin I/O."""
import re
from datetime import date, time, timedelta

_PLACE = r"(?:sal[oó]n|lugar|recinto|jard[ií]n|instalaciones|espacio)"
_NOUN = r"(?:visita|cita|recorrido)"
_WANT = (r"(?:quier[oe]|queremos|quisier[ao]|quisi[eé]ramos|gustar[ií]a|puedo|podemos|podr[ií]a(?:mos)?|necesit(?:o|amos)|se puede|cu[aá]ndo|vamos a|me interesa)")
_SEE = (rf"(?:(?:visitar|(?:ir|pasar?|pasamos)\s+a\s+(?:ver|conocer))(?:los|las|lo)?\b(?:\s+(?:el|la|las|su|sus|al)\s+{_PLACE}\b)?|(?:conocer|ver)\s+(?:el|la|las|su|sus|al)\s+{_PLACE}\b(?!\s+(?:en\s+(?:fotos?|videos?)|desde)))")
_ASKS = re.compile(rf"\b{_WANT}\b[^.;?!\n]{{0,40}}\b{_SEE}|\b{_WANT}\s+(?:\w+\s+)?(?:una?\s+)?{_NOUN}\b"
                   rf"|\b(?:agend\w+|program\w+|reagend\w+|apart\w+|hacer|sacar|cambi\w+|das?|dan|dar)\s+(?:me\s+|nos\s+)?(?:(?:una?|mi|la)\s+)?{_NOUN}\b"
                   rf"|\b(?:tienen?|hay)\s+(?:una?\s+)?{_NOUN}s?\b"
                   rf"|^\W*(?:hola\W+)?(?:una?\s+)?{_NOUN}\b(?!\s+(?:del?|que|fue|estuvo))", re.IGNORECASE)
_REFUSES = re.compile(rf"\b(?:no|ya no|cancel\w+)\b[^.,;?!\n]{{0,25}}\b(?:{_NOUN}|visitar)", re.IGNORECASE)

_WEEKDAYS = {d: i for i, d in enumerate(("lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"))}
_TOMORROW = re.compile(r"(?<!\bla )(?<!\bpasado )\bmanana\b")
_TIME = (re.compile(r"\b(?:a|tipo|como a) las? (\d{1,2})(?::(\d{2}))?(?!\d)\s*(am|pm|a\.\s?m|p\.\s?m|de la manana|de la tarde|de la noche)?"),
         re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.\s?m|p\.\s?m|de la manana|de la tarde|de la noche)\b"),
         re.compile(r"\b(\d{1,2}):(\d{2})\b(?:\s*(?:hrs?|horas))?()"))


_DAY_NUMBER = r"(\d{1,2})\b(?!\s*(?::|am\b|pm\b|[ap]\.|hrs?\b|horas|de\b|/|-|personas|invitados|mil\b))"
_NAMED_DAY = re.compile(rf"\b({'|'.join(_WEEKDAYS)})\b(?:\s+{_DAY_NUMBER})?")
_NUMBERED_DAY = re.compile(rf"\bel (?:dia )?{_DAY_NUMBER}")
_NOON = re.compile(r"\b(?:al?|a el) medio\s?dia\b")
_FILLER = set("a al el la los de en por para o si ok va vale claro perfecto gracias favor porfa mejor puedo podemos podria podriamos puede puedes pueden ser seria ir voy vamos iria iriamos "
              "pasar paso ahi estaria nos me queda quedaria bien que tal como tipo hrs horas dia hora entonces pues listo proximo degustacion hola quiero queremos necesito necesitamos quisiera gustaria tambien tarde noche manana".split())


_COMPANY = r"(?:espos[oa]|novi[oa]|prometid[oa]|pareja|familia|mama|papa|papas|padres|herman[oa]s?|hij[oa]s?|suegr[oa]s?|amig[oa]s?|jef[ea])"


def wants_visit(text: str) -> bool:
    return bool(_ASKS.search(text)) and not _REFUSES.search(text)


def without_ask(plain: str) -> str:
    """La frase sin «quiero visitar el salón» ni con quién viene."""
    return re.sub(rf"\bcon mis? {_COMPANY}\b", " ", _ASKS.sub(" ", plain, count=1))


def spoken(plain: str) -> str:
    """Las horas dichas con palabras, en cifras: «11 y media», «cuarto para las 5»."""
    plain = re.sub(r"\b(\d{1,2}) y (media|cuarto)\b", lambda m: f"{m[1]}:{30 if m[2] == 'media' else 15}", plain)
    return re.sub(r"\b(?:al? )?(?:un )?cuarto para las? (\d{1,2})\b", lambda m: f"a las {(int(m[1]) - 1) or 12}:45", plain)


def only_when(plain: str) -> bool:
    """Si la frase solo dice cuándo («puedo el sábado a las 11»). «¿Abren a las 9?» pregunta otra cosa. Las fechas llegan como «#»."""
    hours = 0
    for pattern in _TIME:
        plain, found = pattern.subn(" # ", plain)
        hours += found
    for pattern in (_NOON, _NAMED_DAY, _NUMBERED_DAY, re.compile(r"\bpasado manana\b"), _TOMORROW, re.compile(r"\bhoy\b")):
        plain = pattern.sub(" # ", plain)
    if hours > 1:  # «de 6 pm a 1 am» es el horario del evento
        return False
    return "#" in plain and all(word in _FILLER for word in re.findall(r"[a-z0-9]+", plain))


def relative_day(plain: str, today: date) -> date | None:
    """«hoy», «mañana», «pasado mañana», «el 24» o el día de la semana que sigue. `plain` va en minúsculas y sin acentos.
    None si el número no cae en ese día de la semana en los próximos dos meses («martes 8»)."""
    if "pasado manana" in plain:
        return today + timedelta(days=2)
    if _TOMORROW.search(plain):
        return today + timedelta(days=1)
    if re.search(r"\bhoy\b", plain):
        return today
    named, numbered = _NAMED_DAY.search(plain), _NUMBERED_DAY.search(plain)
    number = named[2] if named else numbered[1] if numbered else None
    if number:
        coming = (today + timedelta(days=n) for n in range(62))
        return next((d for d in coming if d.day == int(number) and (not named or d.weekday() == _WEEKDAYS[named[1]])), None)
    return today + timedelta(days=(_WEEKDAYS[named[1]] - today.weekday() - 1) % 7 + 1) if named else None


def hour(plain: str) -> time | None:
    """Sin «am» ni «pm», de 1 a 7 es de la tarde: nadie visita un salón de madrugada, y la respuesta dice la hora completa."""
    plain = spoken(plain)
    if _NOON.search(plain):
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
