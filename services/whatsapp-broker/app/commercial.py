"""Bot comercial · WHATSAPP_COMERCIAL (Op §2.1-§2.3; mockups C01 y C01b; PLAN_FASE3 §3, Sprint 10).

Política determinista sobre las herramientas del core-api (DECISIONES "Diseño del Sprint 10"): el LLM contesta dudas
con el RAG, pero las acciones con fechas, apartados y dinero las decide esta política, nunca el modelo.
Guardarrail 2: toda cifra de dinero que sale sale de estimate_quote; `figures_ok` lo verifica antes de enviar.
"""
import re
import unicodedata
from datetime import date, time
from decimal import Decimal
from typing import NamedTuple

from app import bot, tools, visits
from app.visits import wants_visit

MONTHS = {m: i for i, m in enumerate(["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
                                       "octubre", "noviembre", "diciembre"], start=1)}
DAYS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
EVENTS = [(r"aniversario", "ANIVERSARIO"),  # "aniversario de bodas" es aniversario
          (r"\bboda|nupcial|casamos|casar|(?<!no )\bme caso\b", "BODA"), (r"\bxv\b|quince\s*a|quincea", "XV_ANOS"),
          # "¿son una empresa seria?" no pide un evento corporativo
          (r"corporativ|empresarial|congreso|\bempresa:|\bsomos una empresa\b|\beventos? (?:de )?empresa\b|\b(?:de|para) (?:(?:la|mi|una|nuestra) )?empresa\b(?! (?:seri|confiab|responsab))", "CORPORATIVO")]
# Pedir asesor (MrM 20/11/2026): palabras completas y frases, nunca subcadenas: "250 personas" o "por persona" no cuentan
ASESOR = re.compile(
    r"\b(?:asesor(?:a|es|as)?|humano|(?<!\d\s)ejecutiv[oa]s?"  # "para 200 ejecutivos" son invitados
    r"|(?:con|a)\s+(?:una|un|alguna|algún)\s+(?:persona|humano|ejecutiv[oa])|con\s+alguien|llamar\s+alguien"
    r"|ll[aá]m(?:enme|ame|eme)|me\s+(?:puede[ns]?\s+)?llamar|que\s+me\s+llamen)\b", re.IGNORECASE)
LABEL = {"BODA": "boda", "XV_ANOS": "XV años", "CORPORATIVO": "evento corporativo", "ANIVERSARIO": "aniversario", "OTRO": "evento"}
FIELD_Q = {"tipo de evento": "el tipo de evento", "fecha": "la fecha tentativa", "invitados": "el número de invitados",
           "presupuesto": "tu presupuesto aproximado"}


class Out(NamedTuple):
    """Un mensaje saliente: texto y, si aplica, botones (máx. 3, reglas de WhatsApp)."""
    text: str
    buttons: tuple = ()


def _plain(text: str) -> str:
    return unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()


SCALE_WORD = r"(?:millon(?:es)?|mil|k)\b"
AMOUNT = rf"(\d{{1,3}}(?: \d{{3}})+(?!\d)|\d[\d,.]*)\s*({SCALE_WORD})?"
SCALES = {"millon": 1_000_000, "millones": 1_000_000, "mil": 1000, "k": 1000}
PEOPLE = r"(?:personas|invitados|pax|gente|asistentes|comensales|ejecutiv[oa]s)\b"
YEAR = r"(?:2[5-9]|[34]\d)"  # con dos cifras, menos de 25 es una hora: "20 de marzo de 10 a 3"
DATES = (re.compile(rf"\b(primero|\d{{1,2}})(?:o|ro|ero)?\s*(?:de\s+)?({'|'.join(MONTHS)})\b"
                    rf"(?:\s*(?:de\s+|del\s+)?(\d{{4}})\b|\s+(?:de|del)\s+({YEAR})\b(?!\s*{PEOPLE}))?"),
         re.compile(rf"(?<![\d/-])(\d{{1,2}})([/-])(\d{{1,2}})\2(\d{{4}}|{YEAR})(?![\d/-])"))
# lo que se dice con palabras, en cifras: "un millón", "1 millón 200 mil", "millón y medio"
SPOKEN = ((re.compile(r"\bmedio millon\b"), lambda m: "500 mil"), (re.compile(r"\bun millon\b"), lambda m: "1 millon"),
          (re.compile(r"\b(\d+) millon(?:es)? y medio\b"), lambda m: f"{m[1]}.5 millones"),
          (re.compile(r"\b(\d+) millon(?:es)? (?:y |con )?(\d{1,3}) mil\b"), lambda m: f"{int(m[1]) * 1000 + int(m[2])} mil"))
# de un rango cuenta el tope: "entre 300 y 400 mil", "300 a 400 mil"
THOUSANDS = rf"\$?\s*(?:\d[\d,.]*\s*{SCALE_WORD}|\d{{1,3}}(?:[,.]\d{{3}})+)"
RANGE = re.compile(rf"\bentre\s+\$?\s*{AMOUNT}\s*y\s+(?=\$?\s*\d)|\$?\s*\b{AMOUNT}\s*(?:a|o|-)\s*(?={THOUSANDS})")
NOT_PEOPLE = r"min(?:uto)?s?\b|hora|hrs?\b|[ap]m\b|dia|ano|mesa|silla|nino|meser"
# "200 a 380": cuenta el tope. Solo en el mismo renglón, de tres cifras y sin que le siga una hora, un teléfono o un precio
TOP = (rf"(?:[ \t]*(?:a|o|-)[ \t]*(\d{{3}}|\d,\d{{3}})\b(?![,.:-]\d|[ \t]*(?:\d|{SCALE_WORD}|pesos|mxn|usd|dolares|{NOT_PEOPLE}|por\b|x\b|c/|cada\b|el\b|la\b)))?")
EXTRA = r"\s+mas\s*(?:[^\w\s/]|$|(?:por\s*fa\w*|pls|gracias|a la lista|al evento)\b)"  # "20 personas más" se suman a la lista; "250 más o menos" es la lista
HEADCOUNT = re.compile(rf"(?<![\d,.])(\d(?:[\d,.]*\d)?)[ \t]*({SCALE_WORD})?[ \t]*(?:de[ \t]+)?{PEOPLE}(?!{EXTRA})")
LABELED = re.compile(rf"\b(?:invitados|personas)\s*:\s*(?:unos\s+|entre\s+\d[\d,.]*\s+y\s+)?(\d[\d,.]*)\b{TOP}(?!\s*{SCALE_WORD})")
PER_TABLE = re.compile(rf"\bmesas?\b(?:(?!\by\b)[^\d,;.\n]){{0,20}}\b(?:\d|1\d|2[0-4])[ \t]*{PEOPLE}(?!\s*:)")  # "¿las mesas son de 10 personas?" no es la lista
# dinero que no es el presupuesto del evento: lo que ya se pagó, lo que cobra otro salón, un precio por persona u otra moneda
NOT_BUDGET = re.compile(r"\b(?:deposit|anticipo|pagu?e|pago|abon|transfer|cobra|cotiz(?:o|aron)|enganche|adelant|apart|otro (?:salon|lado|lugar)|cada un)")
NOT_TOTAL = re.compile(r"\s*(?:pesos\s*)?(?:(?:por|x|c/|cada)\s*(?:persona|invitado|cabeza|platillo|cubierto|uno?\b|pax)|dolares|usd|dls)")
# una visita o un pago tienen su propia fecha, salvo que en medio se nombre el evento: "ver el salón para una boda el 20 de marzo"
OTHER_DATE = re.compile(r"\b(?:visit\w*|cita|recorrido|conocer|(?:ver|ir)\b[^.,;?!]*\b(?:salon|lugar|recinto|jardin|instalaciones)|pag\w+|anticipo|deposit\w*|abon\w*|liquid\w*)"
                        r"(?:(?!\b(?:boda|evento|fiesta|xv|aniversario|disponib)|[.,;?!]).){0,40}$")
CHANGED = re.compile(r"\b(?:mejor|sino)\b")
CORRECTS = re.compile(r"\b(?:mejor|sino|perdon|correccion|cambi\w+|ya no|no (?:es|son|van|seran|sera))\b")
DISCARDED = re.compile(r"\ben (?:vez|lugar) del? (?:(?!\b(?:somos|seremos|seriamos|son|seran|serian|es|sera|seria|sea|quiero|queremos|prefiero)\b)[^,.;])*")
EITHER_DAY = re.compile(rf"\b(\d{{1,2}})(?=\s*(?:o|u)\s+(?:el\s+)?\d{{1,2}}\s*(?:de\s+)?({'|'.join(MONTHS)})\b)")  # "el 20 o 27 de marzo"
OR = re.compile(r"\s*(?:de\s+\d{4}\s*)?(?:,\s*)?(?:o|u)\s+(?:el\s+|tal vez\s+|quiza\s+)?")


def _pick(t: str, found: list[tuple[int, int]]) -> int | None:
    """De varios valores (posición, valor), el que vale: el primero o, si el cliente se corrige ("ya no es A, es B"), el nuevo."""
    if not found:
        return None
    if change := CHANGED.search(t):
        return next((v for at, v in found if at > change.start()), found[-1][1])
    return found[-1 if CORRECTS.search(t) else 0][1]


MONEY_IN_TEXT = re.compile(rf"(\$\s?)?(?<![\d,.]){AMOUNT}\s*((?:de\s+)?pesos\b|mxn\b)?")


def amount(raw: str, scale: str | None) -> int | None:
    """Pesos enteros de "1,5" + "millones", "120.000,00" o "400,000"; None si los separadores no se entienden."""
    raw = raw.rstrip(".,").replace(" ", ",")
    grouped = re.fullmatch(r"(\d{1,3}(?:([.,])\d{3})(?:\2\d{3})*)(?:(?!\2)[.,](\d{1,2}))?", raw)
    plain = re.fullmatch(r"(\d+)(?:[.,](\d{1,3}))?", raw)
    if grouped and not (scale or "").startswith("millon"):  # "1.500 millones" es millón y medio, no mil quinientos millones
        whole, cents = re.sub(r"[.,]", "", grouped.group(1)), grouped.group(3)
    elif plain and (scale or len(plain.group(2) or "00") == 2):  # "presupuesto 1,5" sin decir de qué no es una cifra
        whole, cents = plain.groups()
    else:
        return None
    if grouped and scale and int(whole) >= 10_000:  # "50,000 mil": ¿50 mil o 50 millones?
        return None
    return int(Decimal(f"{whole}.{cents or 0}") * SCALES.get(scale or "", 1))


def _dates(t: str, today: date, of_event: bool = True) -> list[tuple[int, int, date]]:
    """(inicio, fin, fecha) de cada fecha escrita. `of_event`: sin las de una visita o un pago."""
    found = []
    for pattern in DATES:
        for m in pattern.finditer(t):
            if of_event and OTHER_DATE.search(t[:m.start()]):
                continue
            if pattern is DATES[0]:
                day, month, year = 1 if m[1] == "primero" else int(m[1]), MONTHS[m[2]], m[3] or m[4]
            else:
                day, month, year = int(m[1]), int(m[3]), m[4]
            try:
                d = date(int(year) + (2000 if len(year) == 2 else 0) if year else today.year, month, day)
                found.append((m.start(), m.end(), d if year or d >= today else date(today.year + 1, month, day)))
            except ValueError:
                continue
    return sorted(found)


def _date(t: str, today: date) -> tuple[date | None, date | None]:
    """(la fecha del evento, la otra opción si dio dos: «el 20 o 27 de marzo»)."""
    t = EITHER_DAY.sub(r"\1 de \2", t)
    found = _dates(t, today)
    picked = _pick(t, [(start, d) for start, _, d in found])
    if len(found) == 2 and picked == found[0][2] != found[1][2] and OR.fullmatch(t[found[0][1]:found[1][0]]):
        return picked, found[1][2]
    return picked, None


def _budget(t: str, wanted: bool) -> int | None:
    """El presupuesto del mensaje. Una cifra suelta solo cuenta junto a la palabra "presupuesto"; otra cantidad de dinero, solo si el
    bot todavía no lo sabe ("ya deposité 20 mil" no lo cambia)."""
    near, clear = [], []
    for m in MONEY_IN_TEXT.finditer(t):
        sign, raw, scale, currency = m.groups()
        value = amount(raw, scale)
        named = re.search(r"presupuesto\D{0,45}$", t[:m.start()])
        if named and value is None:
            return None  # la cifra que dio no se entiende
        if value is None or NOT_TOTAL.match(t[m.end():]):
            continue
        if named or re.match(r"\s*(?:de|como|es (?:el|mi))\s+presupuesto", t[m.end():]):
            if sign or scale or currency or (value >= 1000 and not re.fullmatch(r"20\d\d", raw)):
                near.append((m.start(), value))
        elif near and CORRECTS.search(t) and (sign or scale or currency):  # "mi presupuesto ya no es 400 mil, es 500 mil"
            near.append((m.start(), value))
        elif wanted and not NOT_BUDGET.search(t) and (sign or currency or (scale and "?" not in t)):
            clear.append((m.start(), value))
    if wanted and not near and not clear and (alone := re.fullmatch(rf"\s*{AMOUNT}\s*", t)):  # contesta solo con la cifra
        value = amount(*alone.groups())
        return value if value and value > MAX_GUESTS else None
    return _pick(t, near or clear)


MAX_GUESTS = 5000


ABOUT = r"(?:como|unos|unas|aprox\w*|alrededor de|cerca de)"
ADULTS_AND_KIDS = re.compile(rf"(?<![\d,.])(\d{{1,4}})[ \t]*(?:(adult[oa]s)|ninos|ninas|bebes|menores|jovenes)\b(?!{EXTRA})")
TABLES = re.compile(r"(?<![\d,.])(\d{1,3})[ \t]*mesas?[ \t]*(?:de|con)[ \t]*(\d{1,2})\b(?![,.:]\d)")
PER_PERSON = re.compile(r"(?<!somos )(?<!\d[ ]a )(?<!\d[ ]o )(?<![\d,.])\d[\d,.]*[ \t]*(?:pesos[ \t]*)?(?:(?:por|x|cada)[ \t]+|c/[ \t]*)(?:persona|invitado|cabeza|cubierto|platillo)\b")
ALONE = re.compile(r"(?:^|[\n;]|,(?!\d{3}\b))[ \t-]*(\d{3,4})[ \t]*(?=$|[\n;]|,(?!\d{3}\b))")  # el renglón o la parte de una lista que solo trae la cifra
ADDRESS = re.compile(r"\b(?:direccion|domicilio|av|avenida|calle|colonia|col)\b")  # ahí el número es el de la calle
YEAR_ALONE = re.compile(r"20[2-4]\d")


def _heads(t: str, wanted: bool) -> int | None:
    """La suma de «100 adultos y 50 niños»; solo niños no son la lista, y solo adultos, si el bot la pidió."""
    groups = ADULTS_AND_KIDS.findall(t)
    adults = [n for n, adult in groups if adult]
    if not adults or (len(adults) == len(groups) and not wanted):
        return None
    return sum(int(n) for n, _ in groups)


def _guests(t: str, wanted: bool) -> tuple[int | None, str]:
    """(invitados, el texto sin esos números). Si ya se saben, una pregunta no los cambia, salvo "¿y si somos 300?"."""
    def valid(at: int, raw: str, scale: str | None = None) -> list[tuple[int, int]]:
        n = amount(raw, scale) if scale or re.fullmatch(r"\d{2,4}|\d{1,2}[,.]\d{3}", raw.rstrip(".,")) else None
        return [(at, n)] if n and 10 <= n <= MAX_GUESTS else []

    def top(m: re.Match) -> str:
        return max(m.group(1), m[2] or "" if m.re.groups > 1 else "", key=lambda x: int(re.sub(r"\D", "", x) or 0))

    tables = TABLES.search(t)
    t = PER_PERSON.sub("#", PER_TABLE.sub("#", TABLES.sub("#", t)))
    if wanted:
        t = re.sub(r"\b(\d{3,4})[ \t]*min\b\.?", r"\1 ", t)  # "180 min" es el mínimo: nadie contesta con minutos
    labels = [v for m in LABELED.finditer(t) for v in valid(m.start(), top(m))]
    counts = [v for m in HEADCOUNT.finditer(t) for v in valid(m.start(), m[1], m[2])
              if not (labels and re.search(r":\s*$", t[:m.start()]))  # "Mesas: 20 Invitados: 250": la cifra es de la etiqueta anterior
              and not any(m.start() < at < m.end() and n > v[1] for at, n in labels)]  # "a las 18 invitados: 180"
    if counts:
        found, rest = counts, HEADCOUNT.sub("#", t)
    elif labels:
        found, rest = labels, LABELED.sub("#", t)
    else:
        rest = HEADCOUNT.sub("#", t)
        we_are = r"(?:somos|seremos|seriamos|serian)"
        few = rf"unos?|{we_are}\s+{ABOUT}(?:\s+{ABOUT})?" + (rf"|unas|{we_are}|aprox\w*|caben|cabemos|cabrian|cabriamos|entran|entramos" if wanted else "")
        m = re.search(rf"\b(?:{few})\s+(?:entre\s+\d{{2,4}}\s+y\s+)?(\d{{2,4}})\b(?![,.]\d|\s*(?:{SCALE_WORD}|pesos|mxn|{NOT_PEOPLE})|{EXTRA}|(?:[ \t]*(?:a|o)[ \t]*|-){THOUSANDS}){TOP}", t) or \
            (re.fullmatch(r"\s*(?:como\s+)?(?:entre\s+\d{2,4}\s+y\s+|(?:de\s+)?\d{3}[ \t]*(?:a|o|-)[ \t]*(?=\d{3}\b))?(\d{2,4})\s*(?:mas\s*(?:o|/)\s*menos|aprox\w*)?[^\w$%]*", t) if wanted else None)
        if m and m.re.groups == 1 and YEAR_ALONE.fullmatch(m[1]):  # "2027" es el año de la fecha
            m = None
        found = valid(m.start(), top(m)) if m else []
        if (heads := _heads(t, wanted)) and heads >= max((n for _, n in found), default=10):
            found, rest = [(0, heads)], ADULTS_AND_KIDS.sub("#", rest)
        if wanted and not found and not ADDRESS.search(t):
            found = [v for a in ALONE.finditer(t) if not YEAR_ALONE.fullmatch(a[1]) for v in valid(a.start(), a[1])]
        if wanted and not found and tables:  # "60 mesas de 10 personas"
            found = valid(0, str(int(tables[1]) * int(tables[2])))
    if not wanted and "?" in t and not re.search(r"\b(?:somos|seremos|seriamos|fueramos|serian)\b", t):
        found = []
    return _pick(t, found), rest


def extract(text: str, today: date, wants: tuple | list = ("invitados", "presupuesto")) -> dict:
    """Datos del mensaje (C01: "20 de marzo 2027, unos 250, presupuesto 400 mil"). Lo que no se entiende no se adivina.
    `wants`: lo que el bot todavía no sabe; solo eso se acepta en una respuesta corta ("250", "400 mil")."""
    t = _plain(re.sub(r"(?<=\d)['’](?=\d{3})", ",", text))  # "1'200,000", como se escribe en México
    for pattern, digits in SPOKEN:
        t = pattern.sub(digits, t)
    t = DISCARDED.sub(" ", t)
    args: dict = {}
    named = _affirmed(t)
    for pattern, code in EVENTS:
        if re.search(pattern, named):
            args["event_type"] = code
            if CORRECTS.search(t) or any(re.search(other, t) and not re.search(other, named) for other, _ in EVENTS):
                args["corrects_type"] = True
            break
    d, other = _date(t, today)
    if d:
        args["tentative_date"] = d.isoformat()
    if other:
        args["other_date"] = other.isoformat()
    for pattern in DATES:  # ni la fecha ni un número de personas son dinero, ni al revés
        t = pattern.sub("#", t)
    guests, rest = _guests(t, "invitados" in wants)
    if guests:
        args["guest_count"] = guests
    if budget := _budget(RANGE.sub("", rest), "presupuesto" in wants):
        args["budget"] = budget
    return args


THING = r"(?:(?:una?|unos|unas|el|la)\s+)?\w+(?:\s+(?:de|del|o|y)\s+\w+)*"
NEGATED = re.compile(rf"\bno (?:(?:es|son|sera|seria)\s+{THING}|(?:quer|quier|busc)\w*\s+{THING}(?=\s*(?:[,.;\n]|$|\b(?:sino|pero|mejor)\b)))")
# «boda no, xv años», «era boda pero ahora son xv años»
NOT_THIS_EVENT = re.compile(r"\b(?:bodas?|xv(?: anos)?|quince\w*|aniversario) (?:no|ya no)\b(?=\s*(?:[,.;]|$))|\bera(?:n)? (?:una? )?\w+(?: anos)?(?=,? (?:pero|y) (?:ahora|ya)\b)")


def _affirmed(t: str) -> str:
    """El texto sin los eventos que el cliente descarta: «no es boda, es aniversario», «boda no, xv años»."""
    return NOT_THIS_EVENT.sub(" ", NEGATED.sub(" ", t))


ANNIVERSARY = re.compile(r"\baniversario de (?:(?:las|sus|mis|nuestras) )?(?:bodas?|casad[oa]s)\b")  # no es una boda
BIRTHDAY_XV = re.compile(r"\bcumplean\w* de (?:(?:los|sus|mis) )?(?=xv\b|quince)")  # son XV años, aunque la empresa llame «Cumpleaños» a otro tipo


def said_event(text: str) -> dict:
    """Lo que el core-api necesita para buscar los tipos de evento con el nombre que les da la empresa: el mensaje sin lo que el
    cliente descarta («no es cena de empresa, es un congreso») y si se está corrigiendo."""
    t = _plain(text)
    return {"text": BIRTHDAY_XV.sub("", ANNIVERSARY.sub("aniversario", _affirmed(DISCARDED.sub(" ", t)))), "corrects_type": bool(CORRECTS.search(t))}


def long_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{DAYS[d.weekday()]} {d:%d/%m/%Y}"


def money(value: str) -> str:
    return f"${float(value):,.2f} MXN"


# "$24,650.00 MXN", "19,999 MXN", "20 mil pesos", "1.5 millones": con signo, moneda o "mil/millones" es dinero
FIGURE = re.compile(r"(\$\s?)?(\d[\d,]*(?:\.\d+)?)\s*(mil(?:lones)?\b|millón\b)?\s*(pesos\b|mxn\b)?", re.IGNORECASE)
SCALE = {"mil": 1_000, "millón": 1_000_000, "millones": 1_000_000}


def figures_ok(text: str, allowed: set[str]) -> bool:
    """Guardarrail 2: cada cantidad de dinero de la respuesta está entre las que regresó el motor en este turno."""
    norm = {f"{float(a):.2f}" for a in allowed}
    amounts = [float(n.replace(",", "")) * SCALE.get(scale.lower(), 1)
               for sign, n, scale, currency in FIGURE.findall(text) if sign or scale or currency]
    return all(f"{a:.2f}" in norm for a in amounts)


# Pregunta otra vez por la fecha: «¿ya se liberó?», «¿sigue ocupada?». «¿Tienen valet disponible?» pregunta otra cosa
FREE = r"(?:libre|disponibles?|disponibilidad|ocupad[ao]|apartad[ao])"
ASKS_DAY = re.compile(rf"\bse (?:libero|desocupo|cancelo)\b|\bcancelaron\b|\b(?:sigue|continua)\s+{FREE}\b|\b(?:ya|aun|todavia)\s+(?:esta\s+|no esta\s+)?{FREE}\b"
                      rf"|\b(?:fecha|dia|#)\b[^.;?!]*\b{FREE}\b|(?:^|[?,.;]\s*|\b(?:esta|estan|estara|hay|tienen?|queda\w*|sigue\w*|si|hola|y)\s+){FREE}\b[^.;?!]*(?:\b(?:fecha|dia)\b|#)")
MORE_PEOPLE = re.compile(rf"\b\d{{1,4}}[ \t]*{PEOPLE}{EXTRA}")
# cifras que no contestan cuántos invitados: un correo, un teléfono, una hora o un plazo
NOT_A_COUNT = re.compile(r"\S+@\S+|https?://\S+|\ba las? \d{1,2}|\d{1,2}:\d{2}|\d(?:[ -]?\d){6,}|\d+\s*(?:semanas?|dias?|mes(?:es)?|horas?|hrs?|min(?:utos?)?|anos?|am|pm)\b")


def asks_day(text: str) -> bool:
    t = _plain(text)
    for pattern in DATES:
        t = pattern.sub("#", t)
    return bool(ASKS_DAY.search(t)) and ("?" in text or re.search(r"\bya\b", t) is not None)


HOLD_VERB = re.compile(r"(?:apart|reserv)\w*")
HOLD_FILLER = set("si ok va vale claro dale perfecto por favor porfa porfavor gracias hola entonces pues mejor quiero queremos me nos lo la el los en de del con para a y "
                  "fecha ese esa este esta quedo quedamos opcion lugar salon jardin recinto".split())
ARTICLES = {"el", "la", "de", "del", "los"}
PLACE_WORDS = ARTICLES | {"salon", "jardin", "lugar", "recinto"}


def typed_hold(text: str, locations: dict[str, str]) -> list[str]:
    """Los recintos de la oferta que el cliente aparta escribiendo («sí, apártala», «Jardín Principal»): uno, o todos si no dijo cuál.
    Vacío si el mensaje dice cualquier otra cosa: ahí contesta el flujo de siempre."""
    said = re.findall(r"[a-z0-9]+", _plain(text))
    names = {id_: set(re.findall(r"[a-z0-9]+", _plain(name))) for id_, name in locations.items()}
    verb = any(HOLD_VERB.fullmatch(w) for w in said)
    if "?" in text or "no" in said or any(w not in HOLD_FILLER and not HOLD_VERB.fullmatch(w) and not any(w in n for n in names.values()) for w in said):
        return []
    named = [id_ for id_, words in names.items()
             if words.intersection(said) - set().union(*(n for other, n in names.items() if other != id_))
             - (PLACE_WORDS if len(names) == 1 else ARTICLES)]
    if len(named) == 1:
        return named
    return list(names) if verb or named else []


def _hold_buttons(day: str, locations: dict[str, str]) -> tuple:
    return tuple({"id": f"hold:{id_}:{day}", "title": f"Apartar {name}"} for id_, name in locations.items()) + ({"id": "otra_fecha", "title": "Ver otra fecha"},)


VISIT_WHEN = "¿Qué día y a qué hora te gustaría venir? (por ejemplo: el sábado a las 11)"
CLAUSE = re.compile(r"([,.;?!\n]|\by\b)")
GOES = re.compile(r"\b(?:ir|voy|vamos|iria|iriamos|pasar|paso)\b(?!.*\b(?:por|con|al)\b)")  # «vamos por el 27 de marzo» elige fecha
CAN = re.compile(r"\b(?:puedo|podemos)\b")
YES = set("si sip claro va vale ok dale sale perfecto anotala anotame anota".split())
POLITE = set("por favor porfa gracias esta bien".split())  # acompañan un sí; «gracias» solo no lo es
DECLINES = set("no por favor porfa gracias".split())


class Visit(NamedTuple):
    """Lo que un mensaje dice de la visita. `slot`: día y hora que se pueden dar por buenos. `guess`: día y hora completos que quizá son del
    evento o de un pago: se confirman antes de agendar. `rest`: el mensaje sin lo que es de la visita."""
    slot: dict | None
    guess: dict | None
    rest: str


def _read_visit(text: str, pending: dict | None, wants: list | tuple, today: date, asks: bool, asked: str, offered_dates: list) -> Visit:
    """Solo se da por bueno el mensaje que no dice más que la visita y cuándo («quiero una cita, el sábado, a las 11»), y solo si la pide (`asks`)
    o contesta al bot, que acababa de preguntar por ella (`asked`: "solo" si no preguntó nada más)."""
    t = visits.spoken(_plain(text))
    if not asks and asked and (pending or {}).get("day") and re.fullmatch(r"\s*\d{1,2}\s*", t):  # contesta solo «11»
        t = f"a las {t.strip()}"
    parts = CLAUSE.split(t)
    clear, near, rest, only_visit, follows = [], [], [], True, not asks
    for part, end in zip(parts[::2], [*parts[1::2], ""]):
        named = wants_visit(part)
        said = visits.without_ask(part) if named else part
        dated = DATES[1].sub("#", DATES[0].sub("#", said))
        when, goes = visits.only_when(dated), bool(GOES.search(part))
        if when and (named or goes or CAN.search(part)):
            clear.append(said)
        if when and (named or goes or follows or CAN.search(part)):
            near.append(said)
        follows = named or when and (follows or goes) or follows and visits.only_when(f"{dated} #")
        only_visit = only_visit and visits.only_when(f"{dated} #")
        if not (when and goes):
            rest.append(part + end)

    def slot(said: list[str]) -> dict:
        joined = " , ".join(said)
        days = _dates(joined, today, of_event=False)
        return _slot(days[0][2] if days else visits.relative_day(joined, today), visits.hour(joined), pending)

    # «el 20 de marzo» es la fecha del evento si era lo que se le preguntaba; «voy el 5 de enero» es la visita
    ours = asked and not offered_dates or any(map(CAN.search, near))
    of_event = not asks and asked != "solo" and not any(map(GOES.search, near)) and any("fecha" in wants or d.isoformat() in offered_dates or not ours
                                                                   for _, _, d in _dates(" , ".join(near), today, of_event=False))
    if only_visit and not of_event:
        if not asks and (not near or not asked and not visits.hour(" , ".join(near))):
            return Visit(None, None, text)
        when = slot(near)
        return Visit(None, when, "") if not (asks or asked) and when["day"] and when["hour"] else Visit(when, None, "")
    guess = slot(near) if near else None
    if guess and guess["day"] and guess["hour"]:
        return Visit(slot([]) if asks else None, guess, "".join(rest))
    return Visit(slot(clear) if asks or clear and not of_event else None, None, "".join(rest))


def _slot(day: date | None, at: time | None, pending: dict | None) -> dict:
    new = {"day": day.isoformat() if day else None, "hour": at.strftime("%H:%M") if at else None}
    return {k: v or (pending or {}).get(k) for k, v in new.items()}


def _visit_reply(tenant_id: str, lead_id: str, slot: dict, state: dict) -> str:
    """Anota la visita, o pide lo que falta."""
    day, at = slot["day"], slot["hour"]
    state["asked_visit"] = "" if day and at else "tambien"
    if not day:
        return f"Con gusto te recibimos. ¿Qué día te gustaría venir a las {at}?" if at else f"Con gusto te recibimos. {VISIT_WHEN}"
    if not at:
        return f"Con gusto te recibimos. ¿A qué hora te gustaría venir el {long_date(day)}?"
    booked = tools.book_appointment(tenant_id, lead_id, f"{day}T{at}")
    if booked is None:
        state["visit"], state["asked_visit"] = {}, "tambien"
        return f"El {long_date(day)} a las {at} ya pasó. {VISIT_WHEN}"
    del state["visit"]
    did = "Listo, cambié tu visita al" if booked.get("rescheduled") else "¡Listo! Anoté tu visita al salón para el"
    return f"{did} {long_date(day)} a las {at}. Tu asesor te la confirma. Si necesitas moverla, escríbeme «cambiar mi visita» con el nuevo día y la hora."


def respond(tenant_id: str, phone: str | None, name: str | None, text: str, reply_id: str | None, state: dict, today: date,
            answer=bot.answer, contact_id: str | None = None) -> tuple[list[Out], dict, str | None, bool]:
    """Un turno del bot comercial. Devuelve (mensajes, nuevo estado, lead_id, pasar_a_humano)."""
    state = dict(state)
    wants, pending, asks_visit = state.get("wants", () if state.get("checked") else FIELD_Q), state.get("visit"), not reply_id and wants_visit(text)
    offered_visit, offered_dates, visit = state.pop("visit_offer", None), state.get("alternatives", []), Visit(None, None, text)
    asked_visit, offered_advisor = state.pop("asked_visit", ""), state.pop("offered_advisor", False)
    asked_hold = state.pop("asked_hold", False)
    words = set() if reply_id or "?" in text else set(re.findall(r"\w+", _plain(text)))
    says_yes = bool(words & YES) and words <= YES | POLITE
    accepts = bool(offered_visit) and says_yes
    reads = not accepts and not reply_id and (asks_visit or pending is not None)
    if accepts:
        visit = Visit(offered_visit, None, "")
    elif reads:
        visit = _read_visit(text, pending, wants, today, asks_visit, asked_visit, offered_dates)
    rest = visit.rest
    args = {} if reply_id else extract(rest, today, wants)
    other_day = args.pop("other_date", None)
    said = {} if reply_id else said_event(rest)
    if args.get("corrects_type"):
        said["corrects_type"] = True
    lead = tools.find_or_create_lead(tenant_id, phone, contact_id, first_name=name, **{**args, **said})
    if lead.get("said_event_type"):  # lo nombró como lo llama la empresa
        args["event_type"] = lead["said_event_type"]
    if reads and (salon_day := date.fromisoformat(lead.get("today", today.isoformat()))) != today:
        visit = _read_visit(text, pending, wants, salon_day, asks_visit, asked_visit, offered_dates)  # «mañana» se cuenta desde el día del salón
    slot, guess = visit.slot, visit.guess
    if guess and guess["day"] == lead.get("tentative_date"):  # es la fecha del evento
        slot, guess = _slot(None, None, pending) if asks_visit else None, None
    lead_id, salon = lead["lead_id"], lead.get("tenant", "el salón")
    hello = None if state.get("greeted") else (f"¡Hola{', ' + name.split()[0] if name else ''}! Gracias por escribir a {salon}. "
                                                 "Soy el asistente virtual y te ayudo con disponibilidad, apartado de fecha y dudas.")
    state["greeted"] = True
    state["wants"] = lead["missing"]
    current_event = lead.get("has_current_event", lead.get("stage") == "WON")

    if other_day:
        state["other_day"] = other_day
    elif args.get("tentative_date"):
        state.pop("other_day", None)
    if slot is not None or guess:
        state["visit"] = slot or pending or {}

    def done(outs: list[Out], handoff: bool = False, only_visit: bool = False):
        if guess and not handoff:
            state["visit_offer"], state["asked_visit"] = guess, "solo" if only_visit else "tambien"
            outs = [*outs[:-1], outs[-1]._replace(text=f"{outs[-1].text}\n\nSobre tu visita: ¿te la anoto para el {long_date(guess['day'])} a las "
                                                       f"{guess['hour']}? Contesta «sí», o dime otro día y hora.")]
        elif slot is not None and not only_visit and not handoff:  # también dio datos del evento o preguntó un precio: primero eso
            outs = [*outs[:-1], outs[-1]._replace(text=f"{outs[-1].text}\n\nSobre tu visita: {_visit_reply(tenant_id, lead_id, slot, state)}")]
        if hello and outs:  # el saludo va en el primer mensaje, como en C01
            outs = [Out(f"{hello}\n\n{outs[0].text}", outs[0].buttons)] + outs[1:]
        return outs, state, lead_id, handoff

    def to_advisor(reason: str):
        note = ""
        if (when := guess or slot) is not None:  # la visita que pidió en este mensaje la agenda el asesor
            seen = "visitar el salón" + (f" el {long_date(when['day'])}" if when["day"] else "") + (f" a las {when['hour']}" if when["hour"] else "")
            reason, note = f"{reason}; quiere {seen}", f" Ya le avisé que quieres {seen}, para que te lo confirme."
        tools.handoff(tenant_id, lead_id, reason)
        hi = f"¡Hola{', ' + name.split()[0] if name else ''}! " if hello else ""
        return [Out(f"{hi}Te comunico con un asesor: te atiende una persona de {salon} y te escribe en breve por aquí.{note}")], state, lead_id, True

    offered = (state.get("offer") or {}).get("locations", {})
    confirms = asked_hold and not offered_visit and bool(words & YES) and words <= YES | POLITE | HOLD_FILLER | {"que"}
    if not reply_id and (chosen := typed_hold(text, offered) or (list(offered) if confirms else [])):
        if len(chosen) > 1:
            state["asked_hold"] = True
            return done([Out("¿Cuál te aparto?", _hold_buttons(state["offer"]["date"], offered))])
        reply_id = f"hold:{chosen[0]}:{state['offer']['date']}"
    if reply_id and reply_id.startswith("hold:"):
        offer = state.get("offer") or {}
        _, location_id, *dated = reply_id.split(":")  # los botones enviados antes no traen fecha
        if not (offer.get("date") and location_id in offer.get("locations", {})):
            return done([Out("Esa opción ya no está vigente. Si quieres apartar una fecha, dime cuál te interesa (por ejemplo: 27 de marzo 2027).")])
        if current_event:
            state.pop("offer", None)
            return done([Out("Tu fecha ya está confirmada. Si necesitas algo más de tu evento, escríbenos aquí y tu asesor te atiende.")])
        if dated != [offer["date"]]:
            state["asked_hold"] = True
            return done([Out(f"Para no apartarte una fecha equivocada, confírmame: lo último que te ofrecí es el {long_date(offer['date'])}. "
                             "¿Te lo aparto?", _hold_buttons(offer["date"], offer["locations"]))])
        held = tools.hold_date(tenant_id, lead_id, offer["date"], location_id)
        state.pop("offer", None)
        if held is None:
            return done([Out(f"Lo siento, {offer['locations'][location_id]} ya no está disponible el {long_date(offer['date'])}. "
                             "¿Qué otra fecha te interesa? (por ejemplo: 27 de marzo 2027)")])
        state["held"] = held["date"]
        return done([Out(f"¡Listo! Te aparté {held['location']} el {long_date(held['date'])} por {held.get('hold_hours', 48)} horas sin costo. "
                         "Tu asesor te contacta para enviarte la propuesta formal y el anticipo, que es lo que confirma la fecha.")])
    if reply_id == "otra_fecha":
        state.pop("offer", None)
        state.pop("held", None)
        return done([Out("Claro. ¿Qué otra fecha te interesa? (por ejemplo: 27 de marzo 2027)")])
    if ASESOR.search(text):  # también en el primer mensaje: sin el saludo comercial, que pide datos que ya no toca pedir
        return to_advisor("el cliente pidió a una persona")
    if offered_advisor and not offered_visit:  # «sí» contesta a lo último que se preguntó
        if says_yes:
            return to_advisor("el cliente aceptó hablar con una persona")
        if words & {"no", "gracias"} and words <= DECLINES:
            return done([Out("Está bien. Si tienes otra duda, escríbela aquí.")])

    if args.get("event_type") and lead.get("event_type_offered") is False:
        tools.handoff(tenant_id, lead_id, "la empresa no ofrece ese tipo de evento")
        return done([Out(f"Ese tipo de evento lo revisa un asesor de {salon}: te escribe en breve por aquí.")], handoff=True)

    if guess and not rest:
        return done([Out("Con gusto te recibimos.")], only_visit=True)
    if slot is not None and not guess and not args and not bot.PRICE.search(text):
        reply = _visit_reply(tenant_id, lead_id, slot, state)
        state["asked_visit"] = state.get("asked_visit") and "solo"
        return done([Out(reply)], only_visit=True)

    # "presupuesto 400 mil" (C01) es un dato, no una pregunta de precio; "mi presupuesto es 300 mil, ¿me alcanza?" sí lo es
    if bot.PRICE.search(text) and not (args.get("budget") and "?" not in text):
        estimate = tools.estimate_quote(tenant_id, lead.get("guest_count"), lead.get("tentative_date"), text)
        if estimate.get("ok") and lead.get("guest_count"):
            names = ", ".join(i["name"] for i in estimate["items"])
            reply = (f"Con {lead['guest_count']} invitados, {names}: {money(estimate['total'])} con IVA. El anticipo "
                     f"({float(estimate['deposit_percentage']):g} %) sería de {money(estimate['deposit'])}. Es un estimado del sistema; "
                     "tu asesor te manda la propuesta formal con todo el detalle.")
            allowed = {estimate["total"], estimate["deposit"], estimate["subtotal"], *[i["total"] for i in estimate["items"]]}
            if not figures_ok(reply, allowed):  # nunca debería pasar: la respuesta se arma con los números del motor
                tools.handoff(tenant_id, lead_id, "cifra que no cuadra con el motor")
                return done([Out(bot.QUOTE)], handoff=True)
            return done([Out(reply)])
        if estimate.get("choose"):
            return done([Out(f"Tenemos varias opciones: {', '.join(estimate['choose'])}. ¿De cuál te doy el estimado? "
                             f"(por ejemplo: ¿cuánto cuesta {estimate['choose'][0]}?)")])
        sent = tools.send_quotation(tenant_id, lead_id)
        if sent.get("ok") and sent.get("event_status") == "CANCELLED":
            return done([Out(f"Tu propuesta {sent['folio']} fue aceptada, pero ese evento se canceló; puedes consultarla aquí: "
                             f"{sent['proposal_url']}. Si quieres apartar otra fecha, dime cuál te interesa.")])
        if sent.get("ok") and (current_event or sent.get("event_status")):
            return done([Out(f"Tu propuesta {sent['folio']} ya fue aceptada; puedes consultarla aquí: {sent['proposal_url']}")])
        if sent.get("ok") and sent.get("date_passed"):  # ya no se puede aceptar (#53)
            return done([Out(f"La fecha de tu propuesta {sent['folio']} ya pasó. ¿Qué otra fecha te interesa? (por ejemplo: 27 de marzo 2027)")])
        if sent.get("ok"):
            return done([Out(f"Tu propuesta {sent['folio']} ya está lista; puedes verla y aceptarla en línea aquí: {sent['proposal_url']}")])
        return done([Out(bot.QUOTE)])

    if args.get("tentative_date", today.isoformat()) < today.isoformat():
        return done([Out(f"El {long_date(args['tentative_date'])} ya pasó. ¿Qué otra fecha te interesa? (por ejemplo: 27 de marzo 2027)")])

    if lead["missing"] and (args or not state.get("asked")):
        state["asked"] = True
        tipo = lead.get("event_type_label") or LABEL.get(lead.get("event_type") or "", "evento")
        known = f"¡Qué gusto que nos consideres para tu {tipo}!" if lead.get("event_type") else "Con gusto te ayudo."
        ask = ", ".join(FIELD_Q[f] for f in lead["missing"])
        return done([Out(f"{known} Para revisar disponibilidad y calibrar tu propuesta, ¿me compartes {ask}?")])

    if not args and lead.get("guest_count") and not current_event and MORE_PEOPLE.search(_plain(text)):  # sumarlos aquí los contaría dos veces si se reintenta
        state["wants"] = [*lead["missing"], "invitados"]
        return done([Out(f"Tengo anotados {lead['guest_count']} invitados. ¿Cuántos serían en total?")])

    if "invitados" in lead["missing"] and not current_event and not reply_id and not args and re.search(r"\d", NOT_A_COUNT.sub(" ", _plain(text))) and "?" not in text:
        return done([Out("No entendí cuántos invitados serían. ¿Me escribes solo el número? (por ejemplo: 250)")])

    day, size = lead.get("tentative_date"), lead.get("guest_count")
    asks = asks_day(text) and args.get("tentative_date", day) == day
    if day and state.get("held") == day and not current_event and (asks or args.get("guest_count")):
        avail = tools.check_availability(tenant_id, day, size, lead_id)
        held = avail.get("held")
        if held and held["banquet_capacity"] and (size or 0) > held["banquet_capacity"]:
            bigger = {f["location_id"]: f["name"] for f in avail["free"][:2]}
            notice = f"{held['name']}, que tienes apartado, es para {held['banquet_capacity']} invitados y serían {size}."
            if bigger:
                state["offer"] = {"date": day, "locations": bigger}
                state["asked_hold"] = True
                return done([Out(f"{notice} Ese día también tenemos libre {' y '.join(bigger.values())}: ¿lo cambiamos?", _hold_buttons(day, bigger))])
            state["wants"] = [*lead["missing"], "invitados"]
            return done([Out(f"{notice} Si ajustas tu lista, dime cuántos serían; o escribe *asesor* y vemos opciones contigo.")])
        if held and asks:
            return done([Out(f"Sí: tienes apartado {held['name']} el {long_date(day)}. Te quedan {held['hold_hours']} h; el anticipo es lo que confirma la fecha.")])
        if not held:  # el apartado venció o se liberó
            state.pop("held")
            state.pop("checked", None)
    again = (args.get("tentative_date") and "offer" not in state or asks) and state.get("held") != day  # vuelve después de "Ver otra fecha", o pregunta si se liberó
    resized = args.get("guest_count") and state.get("size", size) != size and state.get("held") != day
    if day and not current_event and (state.get("checked") != day or again or resized):
        state["checked"], state["size"] = day, size
        state.pop("offer", None)
        state.pop("alternatives", None)
        avail = tools.check_availability(tenant_id, day, size, lead_id)
        other_day, first = state.pop("other_day", None), ""
        if other_day and not avail["free"] and not avail.get("no_locations"):
            second = tools.check_availability(tenant_id, other_day, size, lead_id)
            if second["free"]:
                first = f"El {long_date(day)} no está disponible. "
                tools.find_or_create_lead(tenant_id, phone, contact_id, tentative_date=other_day)
                avail, other_day, state["checked"] = second, None, other_day
        if avail["free"]:
            free = {f["location_id"]: f["name"] for f in avail["free"][:2]}
            state["offer"] = {"date": avail["date"], "locations": free}
            verb = "está disponible" if len(free) == 1 else "están disponibles"
            text_out = (f"{first}¡Buenas noticias! El {long_date(avail['date'])} {' y '.join(free.values())} {verb} para tu recepción de "
                        f"{size or 'tus'} invitados. Te lo aparto {avail.get('hold_hours', 48)} h sin costo mientras preparamos tu propuesta."
                        + (f" Si prefieres el {long_date(other_day)}, escríbeme esa fecha y la reviso." if other_day else ""))
            return done([Out(text_out, _hold_buttons(avail["date"], free))])
        if avail.get("no_locations"):
            tools.handoff(tenant_id, lead_id, "la empresa no tiene recintos dados de alta")
            return done([Out(f"Un asesor de {salon} revisa la disponibilidad del {long_date(avail['date'])} y te escribe en breve por aquí.")], handoff=True)
        if (lead.get("guest_count") or 0) > (avail.get("max_capacity") or float("inf")):
            state["wants"] = [*lead["missing"], "invitados"]  # la respuesta puede ser solo "300"
            return done([Out(f"Para {lead['guest_count']} invitados no tenemos un recinto: el más grande es para {avail['max_capacity']}. "
                             "Si ajustas tu lista, dime cuántos serían; o escribe *asesor* y vemos opciones contigo.")])
        state["alternatives"] = avail["alternatives"]
        alts = ", ".join(long_date(a) for a in avail["alternatives"]) or "ninguna cercana"
        return done([Out(f"Esa fecha ya está ocupada. Fechas libres cercanas: {alts}. ¿Te interesa alguna?")])

    reply = answer(tenant_id, text)  # dudas: RAG con guardarrailes (Sprint 9)
    if reply.text == bot.HANDOFF:
        if offered_advisor:  # PLAN_FASE3 §3: no sabe por segunda vez seguida
            return to_advisor("el bot no tuvo el dato dos veces seguidas")
        state["offered_advisor"] = True
    return done([Out(reply.text)])
