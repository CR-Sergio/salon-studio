"""SPRINT11_DISENO §3, §4 y §8: `guest_flow.apply_tap`, la única transición de la fila (pura, sin I/O).

Cada regla del modelo (§8.2) y cada camino roto que encontró TLC (§8.3, docs/sprint11/reporte_tlc.txt) tiene su prueba.
"""
import random
import uuid
from dataclasses import replace
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from app import guest_flow as gf
from app.models import LateTap, RsvpStatus

INV = uuid.UUID("00000000-0000-0000-0000-0000000000aa")
HASH = "a" * 64  # qr_hash del token determinista sign(evento, invitado)
TODAY = date(2027, 3, 1)
MENU = [{"code": "RES", "name": "Medallón de Res al Oporto", "button": "Res"},
        {"code": "SALMON", "name": "Salmón Glaseado Cítrico", "button": "Salmón"},
        {"code": "VEGANO", "name": "Risotto Silvestre Vegano", "button": "Vegano"},
        {"code": "INFANTIL", "name": "Menú Infantil Especial", "button": "Infantil"}]
DETAILS = SimpleNamespace(menu_options=MENU, rsvp_deadline=TODAY + timedelta(days=10))
OPEN = SimpleNamespace()  # Sprint 11: sin events.status todavía (0026), el evento está CONFIRMED
CANCELLED = SimpleNamespace(status="CANCELLED")


def row(n: int = 1, status: RsvpStatus = RsvpStatus.PENDING) -> gf.Row:
    return gf.Row(rsvp_status=status, party_size=n, menu_counts={}, selected_menu=None, qr_code_hash=None)


def tap(r: gf.Row, t, today: date = TODAY, checked_in: bool = False, event=OPEN, details=DETAILS, **kw) -> gf.RsvpOutcome:
    return gf.apply_tap(r, event, details, t, today, checked_in, HASH, **kw)


def confirmed(n: int = 1, code: str = "RES") -> gf.Row:
    return tap(row(n), gf.PickDish(INV, code)).row


def buttons(out: gf.RsvpOutcome) -> list[list[dict]]:
    return [m["buttons"] for m in out.messages if m.get("buttons")]


C, D, P, M = gf.Confirm(INV), gf.Decline(INV), gf.PickDish(INV, "SALMON"), gf.MovePerson(INV, "VEGANO")


# ---------- la tabla: cada estado con cada toque (§8.6) ----------
@pytest.mark.parametrize("start, t, kind, status", [
    (RsvpStatus.PENDING, C, "SHOW_DISHES", RsvpStatus.PENDING),
    (RsvpStatus.PENDING, D, "DECLINED", RsvpStatus.DECLINED),
    (RsvpStatus.PENDING, P, "PASS", RsvpStatus.CONFIRMED),
    (RsvpStatus.PENDING, M, "REFUSED", RsvpStatus.PENDING),
    (RsvpStatus.CONFIRMED, C, "RESEND_PASS", RsvpStatus.CONFIRMED),
    (RsvpStatus.CONFIRMED, D, "DECLINED", RsvpStatus.DECLINED),
    (RsvpStatus.CONFIRMED, P, "PASS", RsvpStatus.CONFIRMED),
    (RsvpStatus.CONFIRMED, M, "DISH_MOVED", RsvpStatus.CONFIRMED),
    (RsvpStatus.DECLINED, C, "SHOW_DISHES", RsvpStatus.DECLINED),
    (RsvpStatus.DECLINED, D, "DECLINED", RsvpStatus.DECLINED),
    (RsvpStatus.DECLINED, P, "PASS", RsvpStatus.CONFIRMED),
    (RsvpStatus.DECLINED, M, "REFUSED", RsvpStatus.DECLINED),
])
def test_tabla_de_transiciones_cada_estado_con_cada_toque(start, t, kind, status):
    start_row = confirmed(2) if start == RsvpStatus.CONFIRMED else replace(row(2), rsvp_status=start)
    out = tap(start_row, t)
    assert (out.kind, out.row.rsvp_status) == (kind, status)
    assert gf.invariant_holds(out.row)


# ---------- reglas del modelo (§8.2) ----------
def test_r1_sin_confirmar_no_hay_pase_y_declinar_borra_el_hash():
    """R1 · camino 1 de §8.3: Confirmar → platillo → No podré asistir dejaba el hash del pase con DECLINED."""
    assert tap(row(), C).row.qr_code_hash is None  # ver los platillos no emite pase
    passed = confirmed()
    assert (passed.rsvp_status, passed.qr_code_hash) == (RsvpStatus.CONFIRMED, HASH)
    declined = tap(passed, D).row
    assert (declined.rsvp_status, declined.qr_code_hash, declined.menu_counts, declined.selected_menu) == (RsvpStatus.DECLINED, None, {}, None)


def test_r2_platillo_otra_vez_da_el_mismo_pase_nunca_un_segundo():
    """R2 · camino 3 de §8.3: platillo → pase → platillo otra vez emitía otro pase con token aleatorio."""
    first = confirmed(code="RES")
    again = tap(first, gf.PickDish(INV, "SALMON"))
    assert again.kind == "PASS" and again.row.qr_code_hash == first.qr_code_hash == HASH


def test_r2b_q2_confirmar_declinar_y_reconfirmar_da_el_mismo_hash():
    """R2b · Q2: se puede cambiar la respuesta y al volver a confirmar llega el mismo pase."""
    first = confirmed()
    back = tap(tap(tap(first, D).row, C).row, gf.PickDish(INV, "VEGANO")).row
    assert back.rsvp_status == RsvpStatus.CONFIRMED and back.qr_code_hash == first.qr_code_hash


def test_r3_evento_no_abierto_rechaza_todo_antes_que_la_fecha_limite():
    """R3 · Q12: un evento que ya no acepta mensajes de invitados no cambia nada y contesta el texto de Q12."""
    late = DETAILS.rsvp_deadline + timedelta(days=1)
    for t in (C, D, P, M):
        out = tap(confirmed(), t, today=late, event=CANCELLED)
        assert (out.kind, out.reason, out.late_tap) == ("REFUSED", "EVENT_NOT_OPEN", None)
        assert out.row == confirmed()
        assert out.messages[0]["text"] == "Este evento fue cancelado; si tienes dudas, escribe al salón"


def test_r5_platillos_como_botones_de_a_3_y_ninguno_pasa_de_20_caracteres():
    """R5 · camino 7 de §8.3: los platillos en lista pedían un toque más. Con 4 opciones salen 2 mensajes (3 + 1) de botones."""
    out = tap(row(), C)
    groups = buttons(out)
    assert [len(g) for g in groups] == [3, 1]
    assert all(len(b["title"]) <= 20 for g in groups for b in g)
    assert [b["id"] for g in groups for b in g] == [f"rsvp:plato:{INV}:{m['code']}" for m in MENU]
    # el toque 2 (cualquier botón de platillo) confirma y emite el pase: 2 toques en total
    assert tap(row(), gf.parse_tap(groups[1][0]["id"])).kind == "PASS"


def test_r6_un_platillo_por_persona_el_toque_2_es_para_toda_la_fila():
    out = tap(row(4), gf.PickDish(INV, "RES"))
    assert out.row.menu_counts == {"RES": 4} and out.row.selected_menu == "RES"
    # Q22: el mensaje opcional del reparto trae los OTROS platillos, como botones de mover
    assert [b["id"] for g in buttons(out) for b in g] == [f"rsvp:mover:{INV}:{c}" for c in ("SALMON", "VEGANO", "INFANTIL")]
    assert any("Pedimos *Res* para los 4" in m.get("text", "") for m in out.messages)
    assert buttons(tap(row(1), gf.PickDish(INV, "RES"))) == []  # una persona: sin reparto


def test_r6_mover_resta_del_platillo_del_grupo_nunca_suma_sola():
    """R6 · CAMBIO_MUEVE_UNO: "cambia el platillo de una persona" leído como +1 dejaba 3 platillos para 2 personas."""
    moved = tap(confirmed(2), gf.MovePerson(INV, "VEGANO"))
    assert moved.kind == "DISH_MOVED" and moved.row.menu_counts == {"RES": 1, "VEGANO": 1}
    assert moved.messages[0]["text"] == "Anotado: 1 Res, 1 Vegano"
    empty = tap(moved.row, gf.MovePerson(INV, "SALMON")).row
    assert empty.menu_counts == {"VEGANO": 1, "SALMON": 1}
    nobody = tap(empty, gf.MovePerson(INV, "SALMON"))
    assert (nobody.kind, nobody.reason, nobody.row) == ("REFUSED", "NOBODY_LEFT_TO_MOVE", empty)
    # tocar otra vez el platillo del grupo vuelve a dejar a los N ahí (empezar de nuevo)
    assert tap(empty, gf.PickDish(INV, "RES")).row.menu_counts == {"RES": 2}


def test_r6_declinar_vacia_el_reparto():
    """R6 · BORRA_PLATILLOS_AL_DECLINAR: B01 seguía contando 2 platillos de una fila que ya no viene."""
    assert tap(confirmed(2), D).row.menu_counts == {}


def test_r6_cambiar_los_pases_pide_el_reparto_nuevo():
    """R6 · REPARTE_AL_CAMBIAR_PASES: el anfitrión bajaba los pases de 2 a 1 y el reparto se quedaba en 2."""
    two = confirmed(2)
    with pytest.raises(gf.EditRefused, match="MENU_COUNTS_MISMATCH"):
        gf.edit_party(two, 1, None, MENU, checked_in=False)
    one = gf.edit_party(two, 1, {"RES": 1}, MENU, checked_in=False)
    assert (one.party_size, one.menu_counts, one.qr_code_hash) == (1, {"RES": 1}, HASH)  # mismo pase: N no va en el QR
    with pytest.raises(gf.EditRefused, match="UNKNOWN_DISH"):
        gf.edit_party(two, 2, {"RES": 1, "SOPA": 1}, MENU, checked_in=False)
    # sin confirmar, los pases cambian solos y el reparto sigue vacío
    assert gf.edit_party(row(2), 5, None, MENU, checked_in=False).menu_counts == {}
    with pytest.raises(gf.EditRefused, match="MENU_COUNTS_MISMATCH"):
        gf.edit_party(row(2), 2, {"RES": 2}, MENU, checked_in=False)


def test_r6_invariante_tras_cualquier_secuencia_de_toques_y_ediciones():
    """Q5 (§8.6): después de cualquier secuencia, CONFIRMED suma party_size y sin CONFIRMED el reparto está vacío."""
    rng = random.Random(11)
    codes = [m["code"] for m in MENU]
    for _ in range(300):
        r = row(rng.randint(1, 6))
        for _ in range(12):
            choice = rng.randrange(5)
            if choice == 4:
                n = rng.randint(1, 6)
                counts = {rng.choice(codes): n} if r.rsvp_status == RsvpStatus.CONFIRMED else None
                r = gf.edit_party(r, n, counts, MENU, checked_in=False)
            else:
                t = [C, D, gf.PickDish(INV, rng.choice(codes)), gf.MovePerson(INV, rng.choice(codes))][choice]
                r = tap(r, t).row
            assert gf.invariant_holds(r), r


def test_r8_q3_un_dia_despues_de_la_fecha_limite_los_cuatro_toques_se_rechazan_y_se_anotan():
    """R8 y R8b · Q3: sin la guarda, "No podré asistir" cambiaba la respuesta tarde y Confirmar no quedaba anotado."""
    late = DETAILS.rsvp_deadline + timedelta(days=1)
    pending = row(2)
    for t, kind in ((C, LateTap.CONFIRM), (D, LateTap.DECLINE), (P, LateTap.DISH), (M, LateTap.MOVE)):
        out = tap(pending, t, today=late)
        assert (out.kind, out.reason, out.late_tap, out.row) == ("REFUSED", "RSVP_CLOSED", kind, pending)
        assert out.messages == ({"text": "La fecha para confirmar ya pasó. Escríbele a los anfitriones."},)
    # también un confirmado que quiere declinar o cambiar de platillo
    for t in (D, P, M):
        assert tap(confirmed(2), t, today=late).reason == "RSVP_CLOSED"


def test_q3_el_mismo_dia_de_la_fecha_limite_se_acepta_y_sin_fecha_no_hay_limite():
    assert tap(row(), P, today=DETAILS.rsvp_deadline).kind == "PASS"
    no_deadline = SimpleNamespace(menu_options=MENU, rsvp_deadline=None)
    assert tap(row(), P, today=date(2030, 1, 1), details=no_deadline).kind == "PASS"


def test_q24_un_confirmado_que_toca_confirmar_tarde_recibe_el_mismo_pase_sin_anotar_nada():
    late = DETAILS.rsvp_deadline + timedelta(days=1)
    out = tap(confirmed(), C, today=late)
    assert (out.kind, out.late_tap, out.row) == ("RESEND_PASS", None, confirmed())
    assert out.messages == ({"pass": True},)


def test_r9_q20_q26_despues_de_la_primera_entrada_la_respuesta_y_el_reparto_no_cambian():
    """R9 · CONGELA_AL_ENTRAR: sin congelar, "No podré asistir" dejaba afuera al resto de la fila."""
    two = confirmed(2)
    for t in (D, gf.PickDish(INV, "SALMON"), gf.MovePerson(INV, "VEGANO")):
        out = tap(two, t, checked_in=True)
        assert (out.kind, out.reason, out.row) == ("REFUSED", "ALREADY_CHECKED_IN", two)
    with pytest.raises(gf.EditRefused, match="ALREADY_CHECKED_IN"):
        gf.edit_party(two, 3, {"RES": 3}, MENU, checked_in=True)
    with pytest.raises(gf.EditRefused, match="ALREADY_CHECKED_IN"):
        gf.edit_party(two, 2, {"RES": 1, "VEGANO": 1}, MENU, checked_in=True)  # Q26: el reparto también se congela


def test_r9b_q20_el_pase_sigue_sirviendo_al_resto_y_confirmar_lo_reenvia():
    two = confirmed(2)
    out = tap(two, C, checked_in=True)
    assert out.kind == "RESEND_PASS" and out.row.qr_code_hash == HASH and out.row.rsvp_status == RsvpStatus.CONFIRMED


def test_q25_el_salon_confirma_o_declina_a_mano_sin_la_fecha_limite():
    late = DETAILS.rsvp_deadline + timedelta(days=30)
    out = tap(row(3), gf.PickDish(INV, "VEGANO"), today=late, deadline_applies=False)
    assert (out.kind, out.row.menu_counts, out.row.qr_code_hash) == ("PASS", {"VEGANO": 3}, HASH)
    assert tap(out.row, D, today=late, deadline_applies=False).row.rsvp_status == RsvpStatus.DECLINED
    # pero sigue la misma regla: con alguien adentro, no
    assert tap(out.row, D, today=late, checked_in=True, deadline_applies=False).reason == "ALREADY_CHECKED_IN"


def test_platillo_que_no_esta_en_el_menu_no_cambia_nada():
    out = tap(row(), gf.PickDish(INV, "SOPA"))
    assert (out.kind, out.reason, out.row) == ("REFUSED", "UNKNOWN_DISH", row())


def test_botones_con_identidad_ida_y_vuelta_y_rechazo_de_lo_que_no_es_rsvp():
    for t in (C, D, gf.PickDish(INV, "RES"), gf.MovePerson(INV, "VEGANO")):
        assert gf.parse_tap(gf.tap_id(t)) == t
    for bad in ("rsvp:si", "rsvp:si:no-es-uuid", f"rsvp:plato:{INV}", f"rsvp:plato:{INV}:minúsculas", "hola", f"rsvp:otro:{INV}"):
        with pytest.raises(ValueError):
            gf.parse_tap(bad)
