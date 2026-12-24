"""Fase 4 · croquis B02 (Operativo §2.4 · SRS §6 Fase 4 "distribución métrica de mesas" · FASE4_DISENO §4)."""
import uuid

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError

from app import modules
from app.clock import now_utc
from app.models import Event, EventStatus, Guest, Location, RsvpStatus, UserRole
from tests.test_sprint11 import env, make_event, setup_guests  # noqa: F401


def table(number, x=5.0, y=5.0, **over):
    return {"number": number, "name": None, "shape": "ROUND", "x_m": x, "y_m": y, "length_m": 1.8, "width_m": 1.8, "rotation_deg": 0, "seats": 10, **over}


def guests_by_name(client, env):  # noqa: F811
    return {g["first_name"]: g for g in setup_guests(client, env)}


STAGE = {"kind": "STAGE", "name": "Escenario", "x_m": 15, "y_m": 1.75, "length_m": 10, "width_m": 3.5, "rotation_deg": 0}


@pytest.fixture
def b02(client, env, db):  # noqa: F811
    db.execute(update(Location).where(Location.id == uuid.UUID(env["loc"]["id"])).values(length_m=30, width_m=18))
    db.commit()
    env["url"] = f"/api/v1/events/{env['eid']}/layout"

    def save(version, tables=(), removed=(), elements=(), h=None):
        return client.put(env["url"], json={"version": version, "tables": list(tables), "removed": list(removed), "elements": list(elements)}, headers=h or env["h"])

    env["save"] = save
    env["seat"] = lambda ids, number: client.post(env["url"] + "/seating", json={"guest_ids": ids, "table_number": number}, headers=env["h"])
    env["get"] = lambda: client.get(env["url"], headers=env["h"]).json()
    return env


def test_se_guarda_y_se_lee_en_metros(b02):
    r = b02["save"](0, [table(1, name="Novios")], elements=[STAGE], h=b02["host_h"])
    assert r.status_code == 200, r.text
    got = b02["get"]()
    assert got == r.json()
    assert got["version"] == 1 and got["elements"] == [STAGE]
    assert got["room"] == {"name": "Salón Gran Imperial", "length_m": 30, "width_m": 18}
    assert got["tables"] == [{**table(1, name="Novios"), "seated": 0, "placed": True}]


def test_la_mesa_de_la_lista_aparece_sin_lugar_y_guardar_otra_no_la_toca(client, b02):
    setup_guests(client, b02)
    [pending] = b02["get"]()["tables"]
    assert (pending["number"], pending["placed"], pending["seated"]) == (8, False, 4)
    assert [t["number"] for t in b02["save"](0, [table(1)]).json()["tables"]] == [1, 8]
    placed = b02["save"](1, [table(8, 9)]).json()["tables"]
    assert [(t["number"], t["placed"], t["seated"]) for t in placed] == [(1, True, 0), (8, True, 4)]


def test_dos_personas_editando_no_se_pisan(b02):
    assert b02["save"](0, [table(1)]).status_code == 200
    r = b02["save"](0, [table(1, 20)])
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "LAYOUT_CHANGED")
    assert b02["get"]()["tables"][0]["x_m"] == 5


@pytest.mark.parametrize("tables,elements", [([table(1, 0.5)], []), ([], [{**STAGE, "y_m": 1}])])
def test_nada_se_coloca_fuera_del_recinto(b02, tables, elements):
    r = b02["save"](0, tables, elements=elements)
    assert (r.status_code, r.json()["detail"]["code"]) == (422, "OUT_OF_ROOM")


def test_si_corrigen_las_medidas_del_recinto_lo_que_nadie_movio_no_estorba(b02, db):
    assert b02["save"](0, [table(1, 25)], elements=[STAGE]).status_code == 200
    db.execute(update(Location).values(length_m=17))
    db.commit()
    assert b02["save"](1, [table(1, 25), table(2, 5)], elements=[STAGE]).status_code == 200
    assert b02["save"](2, [table(1, 24)], elements=[STAGE]).status_code == 422


def test_sin_medidas_del_recinto_no_hay_croquis_que_guardar(b02, db):
    db.execute(update(Location).values(length_m=None))
    db.commit()
    assert b02["get"]()["room"]["length_m"] is None
    assert b02["save"](0, [table(1)]).json()["detail"]["code"] == "ROOM_WITHOUT_MEASURES"


@pytest.mark.parametrize("bad", [table(1, width_m=1), table(1, seats=0), table(0), table(1, shape="OVAL"), table(1, rotation_deg=360)])
def test_datos_imposibles(b02, bad):
    assert b02["save"](0, [bad]).status_code == 422


def test_numeros_repetidos(b02):
    assert b02["save"](0, [table(1), table(1)]).status_code == 422
    assert b02["save"](0, [table(1)], removed=[1]).status_code == 422


def test_quitar_una_mesa_con_invitados_pide_vaciarla(client, b02):
    lopez = guests_by_name(client, b02)["Familia López"]
    r = b02["save"](0, removed=[8])
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "TABLE_HAS_GUESTS")
    assert b02["seat"]([lopez["id"]], None).status_code == 200
    assert b02["save"](0, removed=[8]).json()["tables"] == []


def test_quien_declino_no_ocupa_lugar_ni_impide_quitar_la_mesa(client, b02, db):
    setup_guests(client, b02)
    db.execute(update(Guest).where(Guest.first_name == "Familia López").values(rsvp_status=RsvpStatus.DECLINED))
    db.commit()
    assert b02["get"]()["tables"][0]["seated"] == 0
    assert b02["save"](0, removed=[8]).json()["tables"] == []


def test_el_cupo_de_la_mesa_vale_igual_en_b02_y_en_b03(client, b02):
    guests = guests_by_name(client, b02)
    lopez, mateo = guests["Familia López"], guests["Mateo Aréchiga"]
    assert b02["save"](0, [table(1, seats=4), table(2, 9, seats=3)]).status_code == 200
    r = b02["seat"]([lopez["id"]], 2)
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "TABLE_FULL")
    assert b02["seat"]([lopez["id"]], 1).status_code == 200
    patch = f"/api/v1/events/{b02['eid']}/guests/{mateo['id']}"
    r = client.patch(patch, json={"table_number": 1}, headers=b02["h"])
    assert r.status_code == 409 and r.json()["detail"]["message"] == "La mesa 1 tiene 0 lugares libres y quieres sentar a 1 persona"
    assert client.patch(patch, json={"table_number": 2}, headers=b02["h"]).json()["table_number"] == 2


def test_una_fila_en_una_mesa_pasada_se_puede_seguir_editando(client, b02):
    lopez = guests_by_name(client, b02)["Familia López"]  # llegó de la lista con 4 pases
    b02["save"](0, [table(8, seats=2)])
    patch = f"/api/v1/events/{b02['eid']}/guests/{lopez['id']}"
    assert client.patch(patch, json={"group_name": "Novia", "table_number": 8}, headers=b02["h"]).status_code == 200
    assert b02["get"]()["tables"][0]["seated"] == 4


def test_sentar_en_una_mesa_que_ya_no_existe_o_a_alguien_de_otro_evento(client, b02, db):
    lopez = guests_by_name(client, b02)["Familia López"]
    assert b02["seat"]([lopez["id"]], 77).status_code == 404
    other = make_event(db, b02["tid"], b02["loc"]["id"], days=10, title="Otra boda")
    r = client.post(f"/api/v1/events/{other.id}/layout/seating", json={"guest_ids": [lopez["id"]], "table_number": None}, headers=b02["h"])
    assert r.status_code == 404


def test_asignar_por_grupo_no_usa_la_mesa_de_honor_ni_mesas_sin_colocar(client, b02):
    setup_guests(client, b02, [["Ana", "81 1111 1111", "Novia", None, 3], ["Beto", "81 1111 1112", "Novia", None, 2], ["Caro", "81 1111 1113", "Novio", 9, 2],
                               ["Dany", "81 1111 1114", "Novio", None, 4], ["Eva", "81 1111 1115", "Trabajo", None, 9]])
    b02["save"](0, [table(1, seats=5), table(2, 9, seats=4), table(3, 15, shape="VIP", length_m=4.8, width_m=0.9, seats=12)])
    r = client.post(b02["url"] + "/auto-seat", headers=b02["host_h"]).json()
    assert (r["assigned_people"], r["unassigned_people"]) == (9, 9)
    assert {t["number"]: t["seated"] for t in r["tables"]} == {1: 5, 2: 4, 3: 0, 9: 2}
    again = client.post(b02["url"] + "/auto-seat", headers=b02["h"]).json()
    assert (again["assigned_people"], again["unassigned_people"]) == (0, 9)


def test_un_evento_cerrado_se_ve_pero_no_se_cambia(client, b02, db):
    b02["save"](0, [table(1)])
    db.execute(update(Event).where(Event.id == b02["ev"].id).values(status=EventStatus.CLOSED, closed_at=now_utc(), closure_json={}, survey_due_at=now_utc()))
    db.commit()
    assert len(b02["get"]()["tables"]) == 1
    assert b02["save"](1, [table(2)]).status_code == 409
    assert client.post(b02["url"] + "/auto-seat", headers=b02["h"]).status_code == 409


def test_otro_salon_otro_anfitrion_y_el_modulo_apagado(client, b02, make_user, monkeypatch):
    _, other = make_user(role=UserRole.ADMIN)
    _, sibling = make_user(role=UserRole.HOST)
    for h in (other, sibling):
        assert client.get(b02["url"], headers=h).status_code == 404
        assert b02["save"](0, [table(1)], h=h).status_code == 404
    monkeypatch.setattr(modules, "FEATURES_DISABLED", {"CROQUIS_2D"})
    assert client.get(b02["url"], headers=b02["h"]).status_code == 403


def _row(b02, client, name):
    return next(g for g in client.get(f"/api/v1/events/{b02['eid']}/guests", headers=b02["h"]).json() if g["first_name"] == name)


def test_subir_pases_en_b03_no_pasa_el_cupo_de_la_mesa(client, b02):
    lopez = guests_by_name(client, b02)["Familia López"]  # 4 pases en la mesa 8
    b02["save"](0, [table(8, seats=6)])
    url = f"/api/v1/events/{b02['eid']}/guests/{lopez['id']}"
    assert client.patch(url, json={"party_size": 6}, headers=b02["h"]).status_code == 200
    r = client.patch(url, json={"party_size": 7}, headers=b02["h"])
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "TABLE_FULL")
    assert _row(b02, client, "Familia López")["party_size"] == 6
    b02["save"](1, [table(8, seats=2)])
    assert client.patch(url, json={"party_size": 5}, headers=b02["h"]).status_code == 200  # bajar siempre se puede, aunque siga pasada


def test_quien_vuelve_a_confirmar_pierde_la_mesa_si_ya_se_lleno(client, b02):
    guests = guests_by_name(client, b02)
    lopez, mateo = guests["Familia López"]["id"], guests["Mateo Aréchiga"]["id"]
    b02["save"](0, [table(8, seats=4)])

    def rsvp(**body):
        r = client.post(f"/api/v1/events/{b02['eid']}/guests/{lopez}/rsvp", json=body, headers=b02["h"])
        assert r.status_code == 200, r.text
        return r.json()["table_number"]

    rsvp(action="DECLINE")
    assert rsvp(action="CONFIRM", dish="RES") == 8  # nadie tomó su lugar
    rsvp(action="DECLINE")
    assert b02["seat"]([mateo], 8).status_code == 200
    assert rsvp(action="CONFIRM", dish="RES") is None
    assert b02["get"]()["tables"][0]["seated"] == 1


def test_sin_el_modulo_la_lista_asigna_mesa_sin_cupo(client, b02, monkeypatch):
    mateo = guests_by_name(client, b02)["Mateo Aréchiga"]["id"]
    b02["save"](0, [table(8, seats=4)])
    monkeypatch.setattr(modules, "FEATURES_DISABLED", {"CROQUIS_2D"})
    r = client.patch(f"/api/v1/events/{b02['eid']}/guests/{mateo}", json={"table_number": 8}, headers=b02["h"])
    assert r.status_code == 200, r.text


def test_quien_no_asiste_no_cuenta_como_sin_mesa(client, b02):
    mateo = guests_by_name(client, b02)["Mateo Aréchiga"]["id"]
    summary = lambda: client.get(f"/api/v1/events/{b02['eid']}/rsvp-summary", headers=b02["h"]).json()["people"]["without_table"]  # noqa: E731
    assert summary() == 1
    client.post(f"/api/v1/events/{b02['eid']}/guests/{mateo}/rsvp", json={"action": "DECLINE"}, headers=b02["h"])
    assert summary() == 0


@pytest.mark.parametrize("tables,removed", [([table(1, name="a\u0000b")], []), ([], [1099511627776])])
def test_datos_que_la_base_no_guarda(b02, tables, removed):
    assert b02["save"](0, tables, removed).status_code == 422


def test_la_misma_pantalla_repite_un_guardado_cuya_respuesta_se_perdio(client, b02):
    mine, other = str(uuid.uuid4()), str(uuid.uuid4())

    def save(screen, seq, version, *tables):
        return client.put(b02["url"], json={"version": version, "save": {"screen": screen, "seq": seq}, "tables": list(tables)}, headers=b02["h"])

    def numbers():
        return [t["number"] for t in b02["get"]()["tables"]]

    assert save(mine, 1, 0, table(1)).status_code == 200  # la respuesta no llega: la pantalla sigue creyendo que va en la versión 0
    assert save(mine, 2, 0, table(1), table(2, 9)).status_code == 200
    assert save(mine, 3, 0, table(1), table(2, 9), table(3, 14)).json()["version"] == 3
    late = save(mine, 2, 0, table(1, 20))  # uno viejo que llega tarde no deshace el último
    assert (late.status_code, late.json()["version"], numbers()) == (200, 3, [1, 2, 3])
    assert late.json()["tables"][0]["x_m"] == table(1)["x_m"]

    assert save(other, 1, 3, table(4, 5, 14)).status_code == 200
    assert save(mine, 4, 0, table(5, 9, 14)).status_code == 409  # ya guardó alguien más
    assert save(mine, 5, 4, table(5, 9, 14)).status_code == 200
    assert save(mine, 6, 3, table(6, 14, 14)).status_code == 409  # la versión 3 es de antes del cambio ajeno
    assert b02["save"](5, [table(7, 14, 14)]).status_code == 200  # otro cliente, sin identificarse
    assert save(mine, 7, 5, table(8, 14, 5)).status_code == 409


def test_sentar_a_quien_otra_persona_ya_movio_se_rechaza(client, b02, db):
    setup_guests(client, b02, [["Ana", "81 1111 1111", None, None, 2]])
    ana = str(db.scalar(select(Guest.id)))
    b02["save"](0, [table(1), table(2, 9)])

    def seat(number, seen):
        return client.post(b02["url"] + "/seating", json={"guest_ids": [ana], "table_number": number, "seen": {ana: seen}}, headers=b02["h"])

    assert seat(2, None).status_code == 200
    r = seat(1, None)
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "GUEST_MOVED") and "mesa 2" in r.json()["detail"]["message"]
    assert seat(1, 2).status_code == 200


def test_corregir_una_fila_que_cambio_mientras_tanto_se_rechaza(client, b02, db):
    setup_guests(client, b02, [["Ana", "81 1111 1111", None, None, 2]])
    url = f"/api/v1/events/{b02['eid']}/guests/{db.scalar(select(Guest.id))}"
    db.execute(update(Guest).values(allergies="Nueces"))
    db.commit()
    r = client.patch(url, json={"allergies": "Vegetariana", "seen": {"allergies": None}}, headers=b02["h"])
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "GUEST_CHANGED")
    assert client.patch(url, json={"group_name": "Novia", "seen": {"group_name": None}}, headers=b02["h"]).json()["allergies"] == "Nueces"
    r = client.patch(url, json={"allergies": "Nueces y vegetariana", "seen": {"allergies": "Nueces", "rsvp_status": "PENDING"}}, headers=b02["h"])
    assert r.json()["allergies"] == "Nueces y vegetariana"
    assert client.patch(url, json={"allergies": "a\x00"}, headers=b02["h"]).status_code == 422
    r = client.post(url + "/rsvp", json={"action": "CONFIRM", "dish": "RES", "seen": {"menu_counts": {"RES": 1}, "rsvp_status": "CONFIRMED"}}, headers=b02["h"])
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "GUEST_CHANGED")


def test_la_base_no_acepta_una_mesa_a_medias(b02, db):  # migración 0031
    b02["save"](0, [table(1)])
    for change in ("seats = NULL", "x_m = NULL", "seats = 41"):
        with pytest.raises(IntegrityError):
            db.execute(text(f"UPDATE event_tables SET {change}"))
        db.rollback()
