"""Bot comercial · WHATSAPP_COMERCIAL (Op §2.1-§2.3; mockups C01 y C01b; PLAN_FASE3 §3, Sprint 10).

Política determinista sobre las herramientas del core-api (DECISIONES "Diseño del Sprint 10"): el LLM contesta dudas
con el RAG, pero las acciones con fechas, apartados y dinero las decide esta política, nunca el modelo.
Guardarrail 2: toda cifra de dinero que sale sale de estimate_quote; `figures_ok` lo verifica antes de enviar.
"""
import re
import unicodedata
from datetime import date
from typing import NamedTuple

from app import bot, tools

MONTHS = {m: i for i, m in enumerate(["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
                                       "octubre", "noviembre", "diciembre"], start=1)}
DAYS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
EVENTS = [(r"\bboda|nupcial|casamos|casar", "BODA"), (r"\bxv\b|quince\s*a|quincea", "XV_ANOS"), (r"corporativ|empresa|congreso", "CORPORATIVO"),
          (r"aniversario", "ANIVERSARIO")]
# Pedir asesor (MrM 20/11/2026): palabras completas y frases, nunca subcadenas: "250 personas" o "por persona" no cuentan
ASESOR = re.compile(
    r"\b(?:asesor(?:a|es|as)?|humano|ejecutiv[oa]s?"
    r"|(?:con|a)\s+(?:una|un|alguna|algún)\s+(?:persona|humano|ejecutiv[oa])|con\s+alguien|llamar\s+alguien"
    r"|ll[aá]m(?:enme|ame|eme)|me\s+(?:puede[ns]?\s+)?llamar|que\s+me\s+llamen)\b", re.IGNORECASE)
# Piden algo de ventas; "el asesor fue amable" o "al apartar nos prometieron" solo lo cuentan
_ASK = r"(?:quier[oe]s?|queremos|quisier[ao]n?|quisi[eé]ramos|necesit(?:o|amos)|me gustar[ií]a|nos gustar[ií]a|pued[eo]n?|podr[ií]an?|busco|buscamos)"
REQUEST = re.compile(
    rf"^\W*(?:un[a]?\s+)?asesora?\W*$|\b{_ASK}\b.*\b(?:hablar|platicar|comuni\w+|contact\w+|atienda[ns]?|un[a]? asesora?|cotizar\w*|cotizaci[oó]n|apartar|informes|informaci[oó]n|precios?)\b"
    r"|\b(?:cot[ií]z[ae](?:me|nos)|ll[aá]m(?:enme|ame|eme)|que me llamen)\b", re.IGNORECASE)
SALES = re.compile(r"\b(?:cotiza\w*|informes|precios?|cu[aá]nto (?:cuesta|vale|sale)|disponib\w+|apartar)\b", re.IGNORECASE)
LABEL = {"BODA": "boda", "XV_ANOS": "XV años", "CORPORATIVO": "evento corporativo", "ANIVERSARIO": "aniversario", "OTRO": "evento"}
FIELD_Q = {"tipo de evento": "el tipo de evento", "fecha": "la fecha tentativa", "invitados": "el número de invitados",
           "presupuesto": "tu presupuesto aproximado"}


class Out(NamedTuple):
    """Un mensaje saliente: texto y, si aplica, botones (máx. 3, reglas de WhatsApp)."""
    text: str
    buttons: tuple = ()


def _plain(text: str) -> str:
    return unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()


def extract(text: str, today: date) -> dict:
    """Datos del mensaje (C01: "20 de marzo 2027, unos 250, presupuesto 400 mil"). Lo que no se entiende no se adivina."""
    t = _plain(text)
    args: dict = {}
    for pattern, code in EVENTS:
        if re.search(pattern, t):
            args["event_type"] = code
            break
    m = re.search(r"(\d{1,2})\s*de\s*(" + "|".join(MONTHS) + r")(?:\s*(?:de|del)?\s*(\d{4}))?", t) or None
    d = None
    if m:
        day, month, year = int(m.group(1)), MONTHS[m.group(2)], int(m.group(3)) if m.group(3) else None
        try:
            d = date(year or today.year, month, day)
            if not year and d < today:
                d = date(today.year + 1, month, day)
        except ValueError:
            d = None
    else:
        m = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", t)
        if m:
            try:
                d = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
            except ValueError:
                d = None
    if d:
        args["tentative_date"] = d.isoformat()
    m = re.search(r"presupuesto\D{0,25}?(\d[\d,.]*)\s*(millon(?:es)?\b|mil\b|k\b)?", t) or re.search(r"\$\s?(\d[\d,.]*)\s*(mil|k)?", t)
    if m:
        raw = m.group(1)
        if not m.group(2) and re.fullmatch(r"\d{1,3}(?:\.\d{3})+", raw):
            raw = raw.replace(".", "")
        raw = raw.replace(",", "")
        value = float(raw) if raw.replace(".", "", 1).isdigit() else None
        if value:
            mult = {"mil": 1000, "k": 1000}.get(m.group(2) or "", 1_000_000 if (m.group(2) or "").startswith("millon") else 1)
            args["budget"] = int(value * mult)
    m = re.search(r"\b(\d{1,2}[,.]\d{3}|\d{2,4})\s*(?:personas|invitados|pax|gente)", t) or re.search(r"\bunos?\s+(\d{2,4})\b", t)
    if m and 10 <= int(re.sub(r"[,.]", "", m.group(1))) <= 5000:
        args["guest_count"] = int(re.sub(r"[,.]", "", m.group(1)))
    return args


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


def respond(tenant_id: str, phone: str, name: str | None, text: str, reply_id: str | None, state: dict, today: date,
            answer=bot.answer) -> tuple[list[Out], dict, str | None, bool]:
    """Un turno del bot comercial. Devuelve (mensajes, nuevo estado, lead_id, pasar_a_humano)."""
    state = dict(state)
    args = {} if reply_id else extract(text, today)
    lead = tools.find_or_create_lead(tenant_id, phone, first_name=name, **args)
    lead_id, salon = lead["lead_id"], lead.get("tenant", "el salón")
    hello = None if state.get("greeted") else (f"¡Hola{', ' + name.split()[0] if name else ''}! Gracias por escribir a {salon}. "
                                                 "Soy el asistente virtual y te ayudo con disponibilidad, apartado de fecha y dudas.")
    state["greeted"] = True
    current_event = lead.get("has_current_event", lead.get("stage") == "WON")

    def done(outs: list[Out], handoff: bool = False):
        if hello and outs:  # el saludo va en el primer mensaje, como en C01
            outs = [Out(f"{hello}\n\n{outs[0].text}", outs[0].buttons)] + outs[1:]
        return outs, state, lead_id, handoff

    if reply_id and reply_id.startswith("hold:"):
        offer = state.get("offer") or {}
        location_id = reply_id.split(":", 1)[1]
        if not (offer.get("date") and location_id in offer.get("locations", {})):
            return done([Out("Esa opción ya no está vigente. Si quieres apartar una fecha, dime cuál te interesa (por ejemplo: 27 de marzo 2027).")])
        if current_event:
            state.pop("offer", None)
            return done([Out("Tu fecha ya está confirmada. Si necesitas algo más de tu evento, escríbenos aquí y tu asesor te atiende.")])
        held = tools.hold_date(tenant_id, lead_id, offer["date"], location_id)
        state.pop("offer", None)
        if held is None:
            return done([Out(f"Lo siento, {offer['locations'][location_id]} ya no está disponible el {long_date(offer['date'])}. "
                             "¿Qué otra fecha te interesa? (por ejemplo: 27 de marzo 2027)")])
        return done([Out(f"¡Listo! Te aparté {held['location']} el {long_date(held['date'])} por {held.get('hold_hours', 48)} horas sin costo. "
                         "Tu asesor te contacta para enviarte la propuesta formal y el anticipo, que es lo que confirma la fecha.")])
    if reply_id == "otra_fecha":
        state.pop("offer", None)
        return done([Out("Claro. ¿Qué otra fecha te interesa? (por ejemplo: 27 de marzo 2027)")])
    if ASESOR.search(text):  # también en el primer mensaje: sin el saludo comercial, que pide datos que ya no toca pedir
        tools.handoff(tenant_id, lead_id, "el cliente pidió a una persona")
        hi = f"¡Hola{', ' + name.split()[0] if name else ''}! " if hello else ""
        return [Out(f"{hi}Te comunico con un asesor: te atiende una persona de {salon} y te escribe en breve por aquí.")], state, lead_id, True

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
        sent = tools.send_quotation(tenant_id, lead_id)
        if sent.get("ok") and sent.get("event_status") == "CANCELLED":
            return done([Out(f"Tu propuesta {sent['folio']} fue aceptada, pero ese evento se canceló; puedes consultarla aquí: "
                             f"{sent['proposal_url']}. Si quieres apartar otra fecha, dime cuál te interesa.")])
        if sent.get("ok") and (current_event or sent.get("event_status")):
            return done([Out(f"Tu propuesta {sent['folio']} ya fue aceptada; puedes consultarla aquí: {sent['proposal_url']}")])
        if sent.get("ok"):
            return done([Out(f"Tu propuesta {sent['folio']} ya está lista; puedes verla y aceptarla en línea aquí: {sent['proposal_url']}")])
        return done([Out(bot.QUOTE)])

    if lead["missing"] and (args or not state.get("asked")):
        state["asked"] = True
        tipo = LABEL.get(lead.get("event_type") or "", "evento")
        known = f"¡Qué gusto que nos consideres para tu {tipo}!" if lead.get("event_type") else "Con gusto te ayudo."
        ask = ", ".join(FIELD_Q[f] for f in lead["missing"])
        return done([Out(f"{known} Para revisar disponibilidad y calibrar tu propuesta, ¿me compartes {ask}?")])

    if lead.get("tentative_date") and state.get("checked") != lead["tentative_date"]:
        state["checked"] = lead["tentative_date"]
        avail = tools.check_availability(tenant_id, lead["tentative_date"], lead.get("guest_count"), lead_id)
        if avail["free"]:
            free = avail["free"][:2]
            state["offer"] = {"date": avail["date"], "locations": {f["location_id"]: f["name"] for f in free}}
            places = " y ".join(f["name"] for f in free)
            verb = "está disponible" if len(free) == 1 else "están disponibles"
            text_out = (f"¡Buenas noticias! El {long_date(avail['date'])} {places} {verb} para tu recepción de "
                        f"{lead.get('guest_count') or 'tus'} invitados. Te lo aparto {avail.get('hold_hours', 48)} h sin costo mientras preparamos tu propuesta.")
            buttons = tuple({"id": f"hold:{f['location_id']}", "title": f"Apartar {f['name']}"} for f in free) + \
                ({"id": "otra_fecha", "title": "Ver otra fecha"},)
            return done([Out(text_out, buttons)])
        alts = ", ".join(long_date(a) for a in avail["alternatives"]) or "ninguna cercana"
        return done([Out(f"Esa fecha ya está ocupada. Fechas libres cercanas: {alts}. ¿Te interesa alguna?")])

    reply = answer(tenant_id, text)  # dudas: RAG con guardarrailes (Sprint 9)
    return done([Out(reply.text)])
