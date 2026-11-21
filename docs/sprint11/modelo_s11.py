"""Verificador explícito (BFS) del modelo del Sprint 11: invitado + evento.

Gemelo de docs/sprint11/Sprint11.tla, que revisa TLC (correr_tlc.sh). Explora los mismos estados:
el número de estados de cada corrida debe ser igual al de TLC (reporte_tlc.txt).
Uso (desde docs/sprint11): python -I modelo_s11.py . > reporte_modelo.txt
Imprime, por configuración, cada regla rota con su camino más corto (BFS) y escribe
flujo_invitado.mmd, flujo_evento.mmd y flujo_puerta.mmd de la configuración final.
Q5 (MrM 21/11/2026): una fila de GUESTS cubre N personas (aquí N = 1 o 2), con un solo pase
y un platillo por persona (dos platillos, A y B).
Q2: el invitado cambia su respuesta mientras el evento esté CONFIRMED y antes de la fecha límite; al volver a
confirmar recibe el mismo pase. Q3: después de la fecha límite todo toque se rechaza sin cambiar nada y el intento
queda anotado para B01. Q20: después de la primera entrada la respuesta ya no cambia y el pase sigue sirviendo.
"""
from collections import deque
from dataclasses import dataclass, replace
from itertools import product
import sys

DAYS = (100, 91, 90, 60, 30, 29, 10, 0)  # días de anticipación (zona del salón) al cancelar


def grid(d: int) -> int:  # Operativo §3.1: >90 días 80 %; 30-90 días 50 %; <30 días 0 %
    return 80 if d > 90 else 50 if d >= 30 else 0


def policy_pct(d: int) -> int:  # pricing.refund_percentage con la política por defecto (91/80, 30/50, 0/0)
    for m, p in ((91, 80), (30, 50), (0, 0)):
        if d >= m:
            return p
    return 0


@dataclass(frozen=True)
class Cfg:
    fixes: frozenset  # GUARDA_EVENTO, GUARDA_RSVP, SENT_AT_AL_AUTORIZAR, DIA_DEL_SALON, las 3 de platillos (Q5)
    #                   y FECHA_LIMITE, REGISTRA_INTENTO_TARDIO (Q3), CONGELA_AL_ENTRAR (Q20)
    scanner: str  # FIRMA | FIRMA_Y_LISTA
    token: str  # DETERMINISTA (P-41: v1.<evento>.<invitado>.<firma>) | ALEATORIO
    dish_ui: str  # BOTONES | LISTA
    guest: str  # LIBRE (toca lo que quiera) | DIRECTO (solo el siguiente toque útil)
    scanners: int = 1  # escáneres de la puerta trabajando sin red al mismo tiempo (Fase 4)


@dataclass(frozen=True)
class S:
    ev: str = "CONFIRMED"  # CONFIRMED | CANCELLED | CLOSED
    notify: bool = False
    notice: bool = False  # el aviso de cancelación sale a este invitado
    inv: str = "NOT_SENT"  # NOT_SENT | QUEUED | IN_FLIGHT | DELIVERED | SKIPPED
    sent_at: bool = False
    rsvp: str = "PENDING"
    list_msg: bool = False  # llegó la lista (falta abrirla)
    dishes: bool = False  # los platillos están a la vista
    cur: int = 0  # token cuyo hash está en INVITATIONS.qr_code_hash (0 = ninguno)
    issued: int = 0
    pmsg: str = "NONE"  # NONE | QUEUED | IN_FLIGHT
    ptok: int = 0
    phone: frozenset = frozenset()  # tokens de pase que tiene el teléfono
    taps: int = 0  # toques hasta el primer pase (tope 3 = "3 o más")
    first_pass_taps: int = -1
    bad_send: bool = False  # salió un mensaje de invitado autorizado con el evento cancelado
    bad_pass: bool = False  # se autorizó un pase para alguien no confirmado
    pct: int = -1
    expected: int = -1
    refund: str = "NONE"  # NONE | OWED (por registrar) | REGISTERED (PAYMENTS.kind = REFUND)
    survey: bool = False  # salió la encuesta (Op §2.6)
    n: int = 2  # GUESTS.party_size: personas que cubre la fila (Q5)
    g: str = ""  # platillo del grupo (el del toque 2): "" | "A" | "B"
    a: int = 0  # menu_counts["A"]
    b: int = 0  # menu_counts["B"]
    l1: int = 0  # entradas que el escáner 1 marcó sin red y no ha sincronizado
    l2: int = 0  # ídem escáner 2
    synced: int = 0  # entradas ya sincronizadas con el core-api
    late: bool = False  # ya pasó EVENT_DETAILS.rsvp_deadline (Q3)
    late_log: bool = False  # el intento tardío quedó anotado y B01 lo muestra (Q3)
    late_try: bool = False  # fantasma: tocó un botón después de la fecha límite, con el evento CONFIRMED
    late_change: bool = False  # fantasma: un toque cambió la respuesta después de la fecha límite
    frozen_change: bool = False  # fantasma: un toque cambió la respuesta con alguien de la fila ya adentro


def valid_tokens(c: Cfg, s: S) -> set:
    if c.scanner == "FIRMA":
        return set(s.phone)
    return {t for t in s.phone if t == s.cur and s.rsvp == "CONFIRMED" and s.ev != "CANCELLED"}


def entered(s: S) -> int:
    return s.synced + s.l1 + s.l2


INVARIANTS = {
    "SinPaseSinConfirmar": lambda c, s: (s.cur == 0 or s.rsvp == "CONFIRMED") and not s.bad_pass
    and all(s.rsvp == "CONFIRMED" for _ in valid_tokens(c, s)),
    "UnSoloPaseValido": lambda c, s: len(valid_tokens(c, s)) <= 1,
    "CanceladoNoEnvia": lambda c, s: not s.bad_send,
    "AvisoATodoInvitado": lambda c, s: not (s.ev == "CANCELLED" and s.notify and s.inv == "DELIVERED") or s.notice,
    "Reembolso80_50_0": lambda c, s: s.pct == s.expected,
    "CanceladoSinEncuesta": lambda c, s: not (s.survey and s.ev != "CLOSED"),
    # Solo con el invitado DIRECTO: si el invitado toca de más por gusto, no es culpa del diseño
    "RsvpEnDosToques": lambda c, s: c.guest != "DIRECTO" or s.first_pass_taps <= 2,
    # Q5: cada persona de la fila tiene exactamente un platillo; quien no está confirmado no cuenta en B01
    "UnPlatilloPorPersona": lambda c, s: (s.a + s.b == s.n) if s.rsvp == "CONFIRMED" else (s.a + s.b == 0),
    # Q5: un pase de N personas deja entrar a N como máximo
    "EntradasMaxN": lambda c, s: entered(s) <= s.n,
    # Q2: volver a confirmar da el mismo pase (mismo token, mismo hash); nunca existe un segundo pase
    "MismoPaseAlReconfirmar": lambda c, s: len(set(s.phone) | ({s.cur, s.ptok} - {0})) <= 1,
    # Q3: después de la fecha límite ningún toque cambia la respuesta, y cada intento queda anotado para B01
    "SinCambiosTrasFechaLimite": lambda c, s: not s.late_change,
    "IntentoTardioRegistrado": lambda c, s: not s.late_try or s.late_log,
    # Q20: después de la primera entrada la respuesta no cambia y el pase sigue sirviendo para el resto
    "CongeladaTrasEntrar": lambda c, s: not s.frozen_change,
    "PaseSirveAlResto": lambda c, s: not (entered(s) > 0 and s.ev != "CANCELLED") or bool(valid_tokens(c, s)),
}


def counts_for(s: S, n: int) -> tuple:
    """Reparto de platillos al cambiar los pases de una fila confirmada: quita primero del otro platillo, agrega al del grupo."""
    a, b = s.a, s.b
    while a + b > n:
        if s.g == "A" and b:
            b -= 1
        elif s.g == "B" and a:
            a -= 1
        elif a:
            a -= 1
        else:
            b -= 1
    while a + b < n:
        a, b = (a + 1, b) if s.g == "A" else (a, b + 1)
    return a, b


def tap(s: S) -> int:
    return min(s.taps + 1, 3) if not s.phone else s.taps


def answer(s: S) -> tuple:
    return (s.rsvp, s.cur, s.g, s.a, s.b)


def observe(s: S, t: S) -> S:
    """Fantasmas de cada toque del invitado (Observe en el .tla)."""
    changed = answer(t) != answer(s)
    return replace(t, late_try=s.late_try or (s.late and s.ev == "CONFIRMED"),
                   late_change=s.late_change or (s.late and changed),
                   frozen_change=s.frozen_change or (entered(s) > 0 and changed))


def refuse(c: Cfg, s: S, t: S) -> S:
    """apply_tap rechaza el toque; si fue por la fecha límite, lo anota para B01 (Refuse en el .tla)."""
    f = c.fixes
    ev_open = "GUARDA_EVENTO" not in f or s.ev == "CONFIRMED"
    late = "FECHA_LIMITE" in f and s.late
    return replace(t, late_log=s.late_log or (ev_open and late and "REGISTRA_INTENTO_TARDIO" in f))


def steps(c: Cfg, s: S):
    f = c.fixes
    ok_ev = s.ev == "CONFIRMED"
    # --- el anfitrión o el ejecutivo manda las invitaciones (B03)
    if ok_ev and s.inv == "NOT_SENT":
        yield "Enviar invitaciones", replace(s, inv="QUEUED")
    # --- el broker pide permiso al core-api y envía
    if s.inv == "QUEUED":
        if "GUARDA_EVENTO" in f and not ok_ev:
            yield "El core-api niega la invitación [evento cancelado o cerrado]", replace(s, inv="SKIPPED")
        else:
            sa = s.sent_at or "SENT_AT_AL_AUTORIZAR" in f
            yield "Sale la invitación", replace(s, inv="IN_FLIGHT", sent_at=sa, bad_send=s.bad_send or s.ev == "CANCELLED")
    if s.inv == "IN_FLIGHT":
        yield "Llega la invitación", replace(s, inv="DELIVERED", sent_at=True)
        yield "Meta rechaza el envío (reintento)", replace(s, inv="QUEUED")
    # --- la fecha límite de RSVP (Q3)
    if ok_ev and not s.late:
        yield "Pasa la fecha límite", replace(s, late=True)
    # --- toques del invitado: cada uno pasa por apply_tap (sección 4)
    ev_open = "GUARDA_EVENTO" not in f or ok_ev
    late = "FECHA_LIMITE" in f and s.late  # RSVP_CLOSED
    frozen = "CONGELA_AL_ENTRAR" in f and entered(s) > 0  # ALREADY_CHECKED_IN
    if s.inv == "DELIVERED":
        direct = c.guest == "DIRECTO"
        if not (direct and (s.list_msg or s.dishes or s.phone)):
            t = replace(s, taps=tap(s))
            if ev_open and not late and s.rsvp == "CONFIRMED" and s.cur:
                yield "Toca Confirmar [ya confirmado: reenvía su pase]", observe(s, replace(t, pmsg="QUEUED", ptok=s.cur))
            elif ev_open and not late:
                shown = replace(t, bad_send=t.bad_send or s.ev == "CANCELLED")
                shown = replace(shown, dishes=True) if c.dish_ui == "BOTONES" else replace(shown, list_msg=True)
                yield "Toca Confirmar", observe(s, shown)
            else:
                yield "Toca Confirmar [no se acepta]", observe(s, refuse(c, s, t))
        if c.dish_ui == "LISTA" and s.list_msg and not s.dishes:
            yield "Abre la lista de platillos", replace(s, dishes=True, taps=tap(s))
        if s.dishes and not (direct and s.cur):
            t = replace(s, taps=tap(s))
            if ev_open and not late and not frozen:
                if c.token == "DETERMINISTA":
                    tok, issued = 1, 1
                else:
                    tok = min(s.issued + 1, 2)
                    issued = tok
                lab = "Elige platillo" + (" [cambia su respuesta]" if s.rsvp == "DECLINED" else "")
                for dish in ("A", "B"):  # el toque 2 elige el platillo de todos (Q5)
                    a, b = (s.n, 0) if dish == "A" else (0, s.n)
                    yield lab, observe(s, replace(t, rsvp="CONFIRMED", cur=tok, issued=issued, pmsg="QUEUED", ptok=tok,
                                                  g=dish, a=a, b=b))
            else:
                yield "Elige platillo [no se acepta]", observe(s, refuse(c, s, t))
        if not direct and s.rsvp != "DECLINED":
            if ev_open and not late and not frozen:
                cur = 0 if "GUARDA_RSVP" in f else s.cur  # sin la guarda, el hash se queda
                lab = "Toca No podré asistir" + (" [cambia su respuesta]" if s.rsvp == "CONFIRMED" else "")
                clear = "BORRA_PLATILLOS_AL_DECLINAR" in f  # sin la guarda, B01 sigue contando sus platillos
                yield lab, observe(s, replace(s, rsvp="DECLINED", cur=cur, g="" if clear else s.g,
                                              a=0 if clear else s.a, b=0 if clear else s.b))
            else:
                yield "Toca No podré asistir [no se acepta]", observe(s, refuse(c, s, s))
    # --- Q22 · opcional, después del pase: "Si alguien quiere otro platillo, toca uno por persona"
    if s.inv == "DELIVERED" and s.rsvp == "CONFIRMED" and ok_ev and c.guest == "LIBRE":
        other = "B" if s.g == "A" else "A"
        if late or frozen:
            yield "Cambia el platillo de una persona [no se acepta]", observe(s, refuse(c, s, s))
        elif "CAMBIO_MUEVE_UNO" in f:  # pasa a UNA persona del platillo del grupo al otro
            if (s.a if s.g == "A" else s.b) > 0:
                a, b = (s.a - 1, s.b + 1) if s.g == "A" else (s.a + 1, s.b - 1)
                yield "Cambia el platillo de una persona", observe(s, replace(s, a=a, b=b))
        elif s.a + s.b <= s.n:  # lectura ingenua de "+1 Vegano": suma sin quitar
            yield "Cambia el platillo de una persona", observe(s, replace(s, a=s.a + (other == "A"), b=s.b + (other == "B")))
    # --- el anfitrión cambia los pases de la fila en B03 (antes de que entre alguien)
    if ok_ev and entered(s) == 0:
        for n in (1, 2):
            if n != s.n:
                if s.rsvp == "CONFIRMED" and "REPARTE_AL_CAMBIAR_PASES" in f:
                    a, b = counts_for(s, n)
                    yield "El anfitrión cambia los pases", replace(s, n=n, a=a, b=b)
                else:
                    yield "El anfitrión cambia los pases", replace(s, n=n)
    # --- la puerta (Fase 4): cada escaneo deja pasar a una persona; sin red cada escáner solo ve lo suyo
    if ok_ev and valid_tokens(c, s):
        if s.synced + s.l1 < s.n:
            yield "El escáner 1 deja pasar a una persona", replace(s, l1=s.l1 + 1)
        if c.scanners == 2 and s.synced + s.l2 < s.n:
            yield "El escáner 2 deja pasar a una persona", replace(s, l2=s.l2 + 1)
    if s.l1 + s.l2:
        yield "Los escáneres sincronizan", replace(s, synced=entered(s), l1=0, l2=0)
    # --- el pase
    if s.pmsg == "QUEUED":
        ok = ("GUARDA_EVENTO" not in f or ok_ev) and ("GUARDA_RSVP" not in f or (s.rsvp == "CONFIRMED" and s.ptok == s.cur))
        if ok:
            yield "Sale el pase", replace(s, pmsg="IN_FLIGHT", bad_send=s.bad_send or s.ev == "CANCELLED",
                                          bad_pass=s.bad_pass or s.rsvp != "CONFIRMED")
        else:
            yield "El core-api niega el pase", replace(s, pmsg="NONE", ptok=0)
    if s.pmsg == "IN_FLIGHT":
        first = s.first_pass_taps if s.phone else s.taps
        yield "Llega el pase", replace(s, pmsg="NONE", phone=s.phone | {s.ptok}, ptok=0, first_pass_taps=first)
        yield "Meta rechaza el pase (reintento)", replace(s, pmsg="QUEUED")
    # --- el evento (A10, Sprint 11b)
    if ok_ev:
        for d, evening, notify in product(DAYS, (False, True), (False, True)):
            counted = d if ("DIA_DEL_SALON" in f or not evening) else d - 1  # date.today() en UTC: de noche ya es mañana
            yield f"El ADMIN cancela el evento [a {d} días{', después de las 18:00' if evening else ''}]", replace(
                s, ev="CANCELLED", notify=notify, notice=notify and s.sent_at,
                pct=policy_pct(counted), expected=grid(d), refund="OWED" if policy_pct(counted) else "NONE")
        yield "El coordinador cierra el evento", replace(s, ev="CLOSED")
    if s.ev == "CANCELLED" and s.refund == "OWED":
        yield "El ejecutivo registra el reembolso", replace(s, refund="REGISTERED")
    if s.ev == "CLOSED" and not s.survey:
        yield "Al día siguiente sale la encuesta", replace(s, survey=True)


def explore(c: Cfg):
    init = S()
    parent = {init: None}
    q = deque([init])
    broken = {}
    while q:
        s = q.popleft()
        for name, inv in INVARIANTS.items():
            if name not in broken and not inv(c, s):
                broken[name] = s
        for label, t in steps(c, s):
            if t not in parent:
                parent[t] = (s, label)
                q.append(t)
    return parent, broken


def path(parent, s):
    out = []
    while parent[s] is not None:
        prev, label = parent[s]
        out.append(label)
        s = prev
    return list(reversed(out))


def run(name: str, c: Cfg):
    parent, broken = explore(c)
    print(f"\n=== {name}: {len(parent)} estados")
    for rule in INVARIANTS:
        if rule in broken:
            print(f"  ROMPE {rule}:")
            for i, step in enumerate(path(parent, broken[rule]), 1):
                print(f"     {i}. {step}")
    held = [r for r in INVARIANTS if r not in broken]
    print(f"  cumple ({len(held)}): {', '.join(held)}")
    return parent, broken


ALL = frozenset({"GUARDA_EVENTO", "GUARDA_RSVP", "SENT_AT_AL_AUTORIZAR", "DIA_DEL_SALON",
                 "BORRA_PLATILLOS_AL_DECLINAR", "CAMBIO_MUEVE_UNO", "REPARTE_AL_CAMBIAR_PASES",
                 "FECHA_LIMITE", "REGISTRA_INTENTO_TARDIO", "CONGELA_AL_ENTRAR"})

# ---------- vistas para el diagrama (palabras del lector) ----------


def guest_label(s: S) -> str:
    if s.ev != "CONFIRMED":
        return "Evento cancelado o cerrado"
    if s.inv in ("NOT_SENT",):
        return "Sin invitación"
    if s.inv in ("QUEUED", "IN_FLIGHT"):
        return "Invitación en camino"
    if s.rsvp == "DECLINED":
        return "No asistirá"
    if s.rsvp == "CONFIRMED":
        return "Confirmado con pase" if s.cur in s.phone else "Confirmado, pase en camino"
    if s.dishes:
        return "Eligiendo platillo"
    return "Invitado, sin responder"


def door_label(s: S) -> str:
    if s.rsvp != "CONFIRMED" or not s.phone or s.ev == "CANCELLED":
        return "Sin pase válido"
    e = entered(s)
    if e == 0:
        return "Pase válido, nadie ha entrado"
    return "Entraron todos los de la fila" if e >= s.n else "Entraron algunos de la fila"


SHORT = {"El ADMIN cancela el evento": "El ADMIN cancela", "El coordinador cierra el evento": "El coordinador cierra"}


def chart(c, parent, label_fn, title, hidden=()):
    edges = {}
    for s in parent:
        for step, t in steps(c, s):
            a, b = label_fn(s), label_fn(t)
            if a != b and step not in hidden:
                edges.setdefault((a, b), set()).add(SHORT.get(step.split(" [")[0], step) if step.startswith("El ") else step)
    ids = {}

    def nid(x):
        return ids.setdefault(x, f"s{len(ids)}")
    lines = ["---", f"title: {title}", "---", "stateDiagram-v2"]
    start = label_fn(S())
    lines.append(f"    [*] --> {nid(start)}")
    body = []
    for (a, b), labels in sorted(edges.items()):
        body.append(f"    {nid(a)} --> {nid(b)}: {' / '.join(sorted(labels))}")
    for name, i in ids.items():
        lines.append(f'    {i}: {name}')
    return "\n".join(lines + body) + "\n"


def event_label(s: S) -> str:
    if s.ev == "CANCELLED":
        return {"NONE": "Cancelado sin reembolso (0 %)", "OWED": "Cancelado, reembolso por registrar",
                "REGISTERED": "Cancelado, reembolso registrado"}[s.refund]
    if s.ev == "CLOSED":
        return "Cerrado, encuesta enviada" if s.survey else "Cerrado"
    return "Confirmado (anticipo pagado)"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # -I ignora PYTHONIOENCODING; el reporte va en UTF-8
    out = sys.argv[1] if len(sys.argv) > 1 else "."
    base = dict(scanner="FIRMA_Y_LISTA", token="DETERMINISTA", dish_ui="BOTONES", guest="LIBRE")
    # Las mismas corridas que correr_tlc.sh, en el mismo orden
    run("v1_final · diseño final", Cfg(fixes=ALL, **base))
    run("v0_sin_guardas · diseño ingenuo (sin guardas, hoy en UTC)", Cfg(fixes=frozenset(), **base))
    run("v1_token_aleatorio · el pase lleva un número aleatorio", Cfg(fixes=ALL, **{**base, "token": "ALEATORIO"}))
    for missing in ("FECHA_LIMITE", "REGISTRA_INTENTO_TARDIO", "CONGELA_AL_ENTRAR", "CAMBIO_MUEVE_UNO",
                    "REPARTE_AL_CAMBIAR_PASES"):
        run(f"v1_sin_{missing}", Cfg(fixes=ALL - {missing}, **base))
    run("v1_escaner_firma · el escáner solo revisa la firma", Cfg(fixes=ALL, **{**base, "scanner": "FIRMA"}))
    run("v1_firma_aleatorio · escáner solo firma + token aleatorio",
        Cfg(fixes=ALL, **{**base, "scanner": "FIRMA", "token": "ALEATORIO"}))
    run("v1_dos_escaneres · puerta con 2 escáneres sin red", Cfg(fixes=ALL, scanners=2, **base))
    run("v1_directo_botones · invitado directo, platillos en BOTONES", Cfg(fixes=ALL, **{**base, "guest": "DIRECTO"}))
    run("v1_directo_lista · invitado directo, platillos en LISTA",
        Cfg(fixes=ALL, **{**base, "guest": "DIRECTO", "dish_ui": "LISTA"}))
    fc = Cfg(fixes=ALL, **base)
    final, _ = explore(fc)
    with open(f"{out}/flujo_invitado.mmd", "w", encoding="utf-8") as fh:
        fh.write(chart(fc, final, guest_label, "Sprint 11 · Flujo del invitado (diseño final)"))
    with open(f"{out}/flujo_puerta.mmd", "w", encoding="utf-8") as fh:
        fh.write(chart(fc, final, door_label, "Fase 4 · Puerta con un pase de N personas (1 escáner, diseño final)",
                       hidden=("El anfitrión cambia los pases",)))
    with open(f"{out}/flujo_evento.mmd", "w", encoding="utf-8") as fh:
        fh.write(chart(fc, final, event_label, "Sprint 11/11b · Flujo del evento (diseño final)"))
