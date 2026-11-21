"""Verificador explícito (BFS) del modelo del Sprint 11: invitado + evento.

Espejo de docs/sprint11/Sprint11.tla. Se usa porque TLC no está instalado en esta PC.
Uso (desde docs/sprint11): python -I modelo_s11.py . > reporte_modelo.txt
Imprime, por configuración, cada regla rota con su camino más corto (BFS) y escribe
flujo_invitado.mmd y flujo_evento.mmd de la configuración final.
"""
from collections import deque
from dataclasses import dataclass, replace
from itertools import product
import json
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
    fixes: frozenset  # GUARDA_EVENTO, GUARDA_RSVP, SENT_AT_AL_AUTORIZAR, DIA_DEL_SALON
    allow_change: bool  # ¿el invitado puede cambiar su respuesta? (pendiente de MrM)
    scanner: str  # FIRMA | FIRMA_Y_LISTA
    token: str  # DETERMINISTA (P-41: v1.<evento>.<invitado>.<firma>) | ALEATORIO
    dish_ui: str  # BOTONES | LISTA
    guest: str  # LIBRE (toca lo que quiera) | DIRECTO (solo el siguiente toque útil)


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
    days: int = -1
    pct: int = -1
    expected: int = -1
    refund: str = "NONE"  # NONE | OWED (por registrar) | REGISTERED (PAYMENTS.kind = REFUND)
    survey: bool = False  # salió la encuesta (Op §2.6)


def valid_tokens(c: Cfg, s: S) -> set:
    if c.scanner == "FIRMA":
        return set(s.phone)
    return {t for t in s.phone if t == s.cur and s.rsvp == "CONFIRMED" and s.ev != "CANCELLED"}


INVARIANTS = {
    "SinPaseSinConfirmar": lambda c, s: (s.cur == 0 or s.rsvp == "CONFIRMED") and not s.bad_pass
    and all(s.rsvp == "CONFIRMED" for _ in valid_tokens(c, s)),
    "UnSoloPaseValido": lambda c, s: len(valid_tokens(c, s)) <= 1,
    "CanceladoNoEnvia": lambda c, s: not s.bad_send,
    "AvisoATodoInvitado": lambda c, s: not (s.ev == "CANCELLED" and s.notify and s.inv == "DELIVERED") or s.notice,
    "Reembolso80_50_0": lambda c, s: s.pct == s.expected,
    # Solo con el invitado DIRECTO: si el invitado toca de más por gusto, no es culpa del diseño
    "CanceladoSinEncuesta": lambda c, s: not (s.survey and s.ev != "CLOSED"),
    "RsvpEnDosToques": lambda c, s: c.guest != "DIRECTO" or s.first_pass_taps <= 2,
}


def tap(s: S) -> int:
    return min(s.taps + 1, 3) if not s.phone else s.taps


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
    # --- toques del invitado
    if s.inv == "DELIVERED":
        direct = c.guest == "DIRECTO"
        if not (direct and (s.list_msg or s.dishes or s.phone)):
            allowed = ("GUARDA_EVENTO" not in f or ok_ev) and (
                "GUARDA_RSVP" not in f or s.rsvp in ("PENDING", "CONFIRMED") or c.allow_change)
            t = replace(s, taps=tap(s))
            if allowed and s.rsvp == "CONFIRMED" and s.cur:
                yield "Toca Confirmar [ya confirmado: reenvía su pase]", replace(t, pmsg="QUEUED", ptok=s.cur)
            elif allowed:
                shown = replace(t, bad_send=t.bad_send or s.ev == "CANCELLED")
                yield "Toca Confirmar", replace(shown, dishes=True) if c.dish_ui == "BOTONES" else replace(shown, list_msg=True)
            else:
                yield "Toca Confirmar [no se acepta]", t
        if c.dish_ui == "LISTA" and s.list_msg and not s.dishes:
            yield "Abre la lista de platillos", replace(s, dishes=True, taps=tap(s))
        if s.dishes and not (direct and s.cur):
            allowed = ("GUARDA_EVENTO" not in f or ok_ev) and (
                "GUARDA_RSVP" not in f or s.rsvp in ("PENDING", "CONFIRMED") or c.allow_change)
            t = replace(s, taps=tap(s))
            if allowed:
                if c.token == "DETERMINISTA":
                    tok, issued = 1, 1
                else:
                    tok = min(s.issued + 1, 2)
                    issued = tok
                lab = "Elige platillo" + (" [si se permite cambiar la respuesta]" if s.rsvp == "DECLINED" else "")
                yield lab, replace(t, rsvp="CONFIRMED", cur=tok, issued=issued, pmsg="QUEUED", ptok=tok)
            else:
                yield "Elige platillo [no se acepta]", t
        if not direct:
            allowed = ("GUARDA_EVENTO" not in f or ok_ev) and (
                "GUARDA_RSVP" not in f or s.rsvp == "PENDING" or (c.allow_change and s.rsvp == "CONFIRMED"))
            if allowed and s.rsvp != "DECLINED":
                cur = 0 if "GUARDA_RSVP" in f else s.cur  # sin la guarda, el hash se queda
                lab = "Toca No podré asistir" + (" [si se permite cambiar la respuesta]" if s.rsvp == "CONFIRMED" else "")
                yield lab, replace(s, rsvp="DECLINED", cur=cur)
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
                days=d, pct=policy_pct(counted), expected=grid(d), refund="OWED" if policy_pct(counted) else "NONE")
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


def run(name: str, c: Cfg, only=None):
    parent, broken = explore(c)
    print(f"\n=== {name}: {len(parent)} estados")
    for rule in INVARIANTS:
        if only and rule not in only:
            continue
        if rule in broken:
            print(f"  ROMPE {rule}:")
            for i, step in enumerate(path(parent, broken[rule]), 1):
                print(f"     {i}. {step}")
        else:
            print(f"  cumple {rule}")
    return parent, broken


ALL = frozenset({"GUARDA_EVENTO", "GUARDA_RSVP", "SENT_AT_AL_AUTORIZAR", "DIA_DEL_SALON"})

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
    out = sys.argv[1] if len(sys.argv) > 1 else "."
    base = dict(allow_change=True, scanner="FIRMA_Y_LISTA", token="DETERMINISTA", dish_ui="BOTONES", guest="LIBRE")
    run("v0 · diseño ingenuo (sin guardas, hoy en UTC)", Cfg(fixes=frozenset(), **base))
    for a in (True, False):
        for tok in ("DETERMINISTA", "ALEATORIO"):
            run(f"v1 · diseño final, cambiar respuesta={a}, token={tok}",
                Cfg(fixes=ALL, **{**base, "allow_change": a, "token": tok}))
    run("v1 · escáner que solo revisa la firma", Cfg(fixes=ALL, **{**base, "scanner": "FIRMA"}),
        only={"SinPaseSinConfirmar", "UnSoloPaseValido"})
    run("v1 · escáner solo firma + token aleatorio", Cfg(fixes=ALL, **{**base, "scanner": "FIRMA", "token": "ALEATORIO"}),
        only={"UnSoloPaseValido"})
    run("v1 · invitado directo, platillos en BOTONES", Cfg(fixes=ALL, **{**base, "guest": "DIRECTO"}), only={"RsvpEnDosToques"})
    run("v1 · invitado directo, platillos en LISTA", Cfg(fixes=ALL, **{**base, "guest": "DIRECTO", "dish_ui": "LISTA"}),
        only={"RsvpEnDosToques"})
    fc = Cfg(fixes=ALL, **base)
    final, _ = explore(fc)
    with open(f"{out}/flujo_invitado.mmd", "w", encoding="utf-8") as fh:
        fh.write(chart(fc, final, guest_label, "Sprint 11 · Flujo del invitado (diseño final)"))
    with open(f"{out}/flujo_evento.mmd", "w", encoding="utf-8") as fh:
        fh.write(chart(fc, final, event_label, "Sprint 11/11b · Flujo del evento (diseño final)"))
