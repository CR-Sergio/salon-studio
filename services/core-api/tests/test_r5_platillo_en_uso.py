"""#66 · EVENT_DETAILS: un platillo que ya eligieron filas confirmadas no se quita ni cambia de código (R6, DEC Q5)."""
import threading
import uuid

from app import guest_flow
from app.db import SessionLocal
from app.routers.guest_tools import apply_and_save, lock_guest
from tests.test_sprint11 import DETAILS, LOPEZ, MENU, env, send_all, setup_guests, tap  # noqa: F401

SIN_RES = [m for m in MENU if m["code"] != "RES"]


def put_menu(client, env, menu):
    return client.put(f"/api/v1/events/{env['eid']}/details", json={**DETAILS, "menu_options": menu}, headers=env["h"])


def menu_codes(client, env):
    return [m["code"] for m in client.get(f"/api/v1/events/{env['eid']}/details", headers=env["h"]).json()["menu_options"]]


def confirmed_with_res(client, env, db):
    setup_guests(client, env)
    inv = send_all(client, env, db)[LOPEZ]
    assert tap(client, env, LOPEZ, f"rsvp:plato:{inv.id}:RES").json()["kind"] == "PASS"
    return inv


def test_66_quitar_o_recodificar_un_platillo_elegido_responde_409(client, env, db):
    confirmed_with_res(client, env, db)
    recoded = [{**MENU[0], "code": "TERNERA"}, *MENU[1:]]
    for menu in (SIN_RES, recoded):
        r = put_menu(client, env, menu)
        assert r.status_code == 409, r.text
        detail = r.json()["detail"]
        assert detail["code"] == "MENU_OPTION_IN_USE"
        assert "Medallón de Res al Oporto" in detail["message"] and "4 personas confirmadas" in detail["message"]
        assert menu_codes(client, env) == [m["code"] for m in MENU]


def test_66_renombrar_con_el_mismo_codigo_o_quitar_uno_sin_elecciones_se_permite(client, env, db):
    confirmed_with_res(client, env, db)
    renamed = {**MENU[0], "name": "Filete de Res", "button": "Filete", "description": "Con puré"}
    assert put_menu(client, env, [renamed, MENU[1]]).status_code == 200
    assert menu_codes(client, env) == ["RES", "SALMON"]


def test_66_el_guardado_espera_al_toque_de_rsvp_en_curso(client, env, db):
    setup_guests(client, env)
    inv = send_all(client, env, db)[LOPEZ]
    answers = []
    with SessionLocal() as toque:
        guest, event = lock_guest(toque, inv.guest_id)
        apply_and_save(toque, guest, event, guest_flow.PickDish(uuid.UUID(str(inv.id)), "RES"))
        saving = threading.Thread(target=lambda: answers.append(put_menu(client, env, SIN_RES)))
        saving.start()
        saving.join(timeout=2)
        toque.commit()
    saving.join(timeout=15)
    assert [r.status_code for r in answers] == [409]
    assert "RES" in menu_codes(client, env)
