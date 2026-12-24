"""Respuestas de MrM del 24/12/2026: usuario trabajador, anular entradas, mesa del pase enviado, entrar cuenta como confirmado y reglas de invitados."""
import threading
import time
import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event as sa_event
from sqlalchemy import select, text

from app import clock, event_tables
from app.db import engine
from app.main import app as api
from app.models import CheckIn, Event, EventTable, Guest, Invitation, Location, RsvpStatus, TableShape, UserRole
from app.routers import guest_tools, users
from app.routers.survey_tools import _surveyed_guests
from tests.test_door import DEVICE, gate, guest_of, statuses  # noqa: F401
from tests.test_guest_import import xlsx
from tests.test_migrations import _cfg, command
from tests.test_sprint11 import env, make_event, tap  # noqa: F401

WORKERS = "/api/v1/users/workers"


@pytest.fixture
def worker(client, gate):  # noqa: F811
    body = {"full_name": "Recepción 1", "email": "Puerta@Salon.example", "password": "puerta2026"}
    r = client.post(WORKERS, json=body, headers=gate["h"])
    assert (r.status_code, r.json()["role"], r.json()["email"]) == (201, "WORKER", "puerta@salon.example")
    token = client.post("/api/v1/auth/login", json={"email": body["email"], "password": body["password"]}, headers={"X-Client-Type": "native"}).json()["access_token"]
    client.cookies.clear()
    return {"id": r.json()["id"], "h": {"Authorization": f"Bearer {token}"}, **{k: body[k] for k in ("email", "password")}}


def void(client, gate, *entries, h=None):  # noqa: F811
    voids = [{"id": e["id"], "guest_id": e["guest_id"]} for e in entries]
    r = client.post(gate["base"] + "/check-ins", json={"device_id": DEVICE, "entries": [], "voids": voids}, headers=h or gate["h"])
    assert r.status_code == 200, r.text
    return r.json()


# ---------- trabajador ----------
def test_el_trabajador_registra_en_la_puerta_del_evento_de_hoy(gate, worker):  # noqa: F811
    assert gate["door"](worker["h"]).status_code == 200
    assert statuses(gate["sync"](gate["entry"](gate["lopez"], 2), h=worker["h"])) == [("SAVED", None)]


def test_el_trabajador_solo_ve_el_evento_de_hoy_y_el_de_anoche(client, gate, worker, db):  # noqa: F811
    loc = gate["ev"].location_id
    for days in (-2, -1, 1):
        make_event(db, gate["tid"], str(loc), days=120 + days)  # el del fixture es a 120 días
    seen = [e["event_date"] for e in client.get("/api/v1/events", headers=worker["h"]).json()]
    assert seen == [(gate["ev"].event_date + timedelta(days=d)).isoformat() for d in (-1, 0)]


def test_lo_que_quedo_en_un_ipad_sin_red_se_entrega_dias_despues(client, gate, worker, monkeypatch, db):  # noqa: F811
    monkeypatch.setattr(clock, "now_utc", lambda: gate["now"] + timedelta(days=5))
    assert gate["door"](worker["h"]).status_code == 404
    mine, others = gate["entry"](gate["lopez"]), gate["entry"](gate["mateo"])
    gate["sync"](others)
    r = gate["sync"](mine, h=worker["h"])
    assert statuses(r) == [("SAVED", None)] and r.json()["door"] is None  # entregar no vuelve a abrir la lista
    out = void(client, gate, mine, others, h=worker["h"])  # ni deja anular lo que registraron otros, y lo dice
    assert (out["voided"], out["not_voided"]) == ([mine["id"]], [others["id"]])
    assert dict(db.execute(select(CheckIn.id, CheckIn.voided_at.is_not(None))).all()) == {uuid.UUID(mine["id"]): True, uuid.UUID(others["id"]): False}
    monkeypatch.setattr(clock, "now_utc", lambda: gate["now"] + timedelta(days=9))
    assert gate["sync"](gate["entry"](gate["lopez"]), h=worker["h"]).status_code == 404


def test_el_trabajador_no_entra_a_nada_mas(client, gate, worker):  # noqa: F811
    """Todas las rutas del portal, menos las de la puerta y su propia sesión."""
    allowed = {("GET", "/api/v1/events"), ("GET", "/api/v1/events/{event_id}/door"), ("POST", "/api/v1/events/{event_id}/check-ins")}
    checked = 0
    for path, methods in client.get("/openapi.json").json()["paths"].items():
        if path.startswith(("/api/v1/auth", "/api/v1/public", "/api/v1/me", "/api/v1/webhooks", "/health")):
            continue
        url = path.replace("{event_id}", gate["eid"])
        while "{" in url:
            url = url[:url.index("{")] + str(uuid.uuid4()) + url[url.index("}") + 1:]
        for method in methods:
            if (method.upper(), path) in allowed:
                continue
            r = client.request(method.upper(), url, headers=worker["h"], json={})
            assert r.status_code == 403, (method, path, r.status_code, r.text[:200])
            checked += 1
    assert checked > 80


def test_me_no_le_da_el_plan_al_trabajador(client, worker):
    tenant = client.get("/api/v1/me", headers=worker["h"]).json()["tenant"]
    assert (tenant["limits"], tenant["contracted_modules"], tenant["stage_labels"]) == ({}, [], {})
    assert "CHECKIN_QR" in tenant["modules"]


def test_solo_el_administrador_de_su_salon_administra_trabajadores(client, gate, worker, make_user):  # noqa: F811
    _, other = make_user(role=UserRole.ADMIN)
    _, sales = make_user(role=UserRole.SALES)
    url = f"{WORKERS}/{worker['id']}"
    assert client.get(WORKERS, headers=other).json() == []
    assert client.patch(url, json={"full_name": "X"}, headers=other).status_code == client.delete(url, headers=other).status_code == 404
    body = {"full_name": "X", "email": "x@salon.example", "password": "puerta2026"}
    for h in (sales, gate["host_h"], worker["h"]):
        got = client.get(WORKERS, headers=h), client.post(WORKERS, json=body, headers=h), client.patch(url, json=body, headers=h), client.delete(url, headers=h)
        assert [r.status_code for r in got] == [403] * 4
    assert client.patch(url, json={"full_name": "  "}, headers=gate["h"]).status_code == 422
    admin_id = client.get("/api/v1/me", headers=gate["h"]).json()["id"]
    assert client.delete(f"{WORKERS}/{admin_id}", headers=gate["h"]).status_code == 404  # solo trabajadores
    r = client.post(WORKERS, json={"full_name": "Otro", "email": "PUERTA@salon.example", "password": "puerta2026"}, headers=other)
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "EMAIL_TAKEN")


def test_cambiar_la_contrasena_saca_a_los_ipads_y_quitar_al_trabajador_conserva_sus_entradas(client, gate, worker, db):  # noqa: F811
    assert statuses(gate["sync"](gate["entry"](gate["lopez"], 2), h=worker["h"])) == [("SAVED", None)]
    url = f"{WORKERS}/{worker['id']}"
    assert client.patch(url, json={"full_name": "Puerta jardín"}, headers=gate["h"]).json()["full_name"] == "Puerta jardín"
    assert gate["door"](worker["h"]).status_code == 200
    assert client.patch(url, json={"password": "otra-clave-9"}, headers=gate["h"]).status_code == 200
    assert gate["door"](worker["h"]).status_code == 401
    assert client.delete(url, headers=gate["h"]).status_code == 204
    entry = db.scalar(select(CheckIn))
    assert (entry.people, entry.user_id) == (2, None)


def test_cambiar_el_correo_tambien_saca_a_los_ipads(client, gate, worker):  # noqa: F811
    assert client.patch(f"{WORKERS}/{worker['id']}", json={"email": "nuevo@salon.example"}, headers=gate["h"]).status_code == 200
    assert gate["door"](worker["h"]).status_code == 401


def test_hay_un_tope_de_trabajadores(client, gate, worker, monkeypatch):  # noqa: F811
    monkeypatch.setattr(users, "MAX_WORKERS", 1)
    assert client.post(WORKERS, json={"full_name": "Otro", "email": "otro@salon.example", "password": "puerta2026"}, headers=gate["h"]).status_code == 409


def race(gate, worker, body, pause_after, h):  # noqa: F811
    """Detiene la petición de la puerta en `pause_after` y quita al trabajador en ese momento."""
    out, paused = {}, threading.Event()

    def pause(_conn, _cur, statement, *_):
        if statement.startswith(pause_after) and not paused.is_set():
            paused.set()
            time.sleep(0.5)

    calls = {"door": lambda c: c.post(gate["base"] + "/check-ins", json={"device_id": DEVICE, **body}, headers=h),
             "delete": lambda c: c.delete(f"{WORKERS}/{worker['id']}", headers=gate["h"])}
    run = lambda name: out.update({name: calls[name](TestClient(api, raise_server_exceptions=False)).status_code})  # noqa: E731
    threads = [threading.Thread(target=run, args=(name,)) for name in calls]
    sa_event.listen(engine, "after_cursor_execute", pause)
    try:
        threads[0].start()
        assert paused.wait(5)
        threads[1].start()
        for t in threads:
            t.join(20)
    finally:
        sa_event.remove(engine, "after_cursor_execute", pause)
    return out


@pytest.mark.parametrize("who", ["admin", "worker"])
@pytest.mark.parametrize("pause_after", ["UPDATE check_ins", "SELECT check_ins.id", "SELECT guests.id"])
def test_quitar_a_un_trabajador_mientras_se_anula_no_traba_a_nadie(gate, worker, who, pause_after):  # noqa: F811
    entries = sorted((gate["entry"](gate["lopez"], 1) for _ in range(2)), key=lambda e: e["id"], reverse=True)
    gate["sync"](*entries, h=worker["h"])
    body = {"entries": [], "voids": [{"id": e["id"], "guest_id": e["guest_id"]} for e in entries]}
    # si la cuenta se fue antes de que la puerta llegara a sus entradas, el iPad conserva la cola y pide volver a entrar
    door = 401 if (who, pause_after) == ("worker", "SELECT guests.id") else 200
    assert race(gate, worker, body, pause_after, gate["h"] if who == "admin" else worker["h"]) == {"door": door, "delete": 204}


def test_quitar_a_un_trabajador_mientras_entrega_y_anula(gate, worker):  # noqa: F811
    old, new = gate["entry"](gate["lopez"], 1), gate["entry"](gate["lopez"], 1)
    gate["sync"](old, h=worker["h"])
    body = {"entries": [new], "voids": [{"id": old["id"], "guest_id": old["guest_id"]}]}
    assert race(gate, worker, body, "INSERT INTO check_ins", worker["h"]) == {"door": 200, "delete": 204}


def test_quitar_a_un_trabajador_mientras_registra_una_entrada(gate, worker):  # noqa: F811
    assert race(gate, worker, {"entries": [gate["entry"](gate["lopez"])], "voids": []}, "SELECT users.id \nFROM users", worker["h"]) == {"door": 200, "delete": 204}


def test_quitar_a_un_trabajador_mientras_anulan_entradas_con_el_id_repetido(gate, worker):  # noqa: F811
    """La segunda se guardó con el id derivado: la puerta la bloquea en el mismo orden que la baja."""
    first = gate["entry"](gate["lopez"], id="ffffffff-ffff-4fff-bfff-ffffffffffff")
    second = gate["entry"](gate["mateo"], id=first["id"])
    gate["sync"](first, second, h=worker["h"])
    body = {"entries": [], "voids": [{"id": e["id"], "guest_id": e["guest_id"]} for e in (first, second)]}
    assert race(gate, worker, body, "UPDATE check_ins", gate["h"]) == {"door": 200, "delete": 204}


def test_quitar_a_un_trabajador_ajeno_no_espera_candados_de_otro_salon(gate, worker, make_user):  # noqa: F811
    gate["sync"](gate["entry"](gate["lopez"]), h=worker["h"])
    _, other = make_user(role=UserRole.ADMIN)
    out = {}
    with engine.connect() as conn:
        conn.exec_driver_sql("SELECT id FROM check_ins FOR UPDATE")
        t = threading.Thread(target=lambda: out.update(status=TestClient(api).delete(f"{WORKERS}/{worker['id']}", headers=other).status_code))
        t.start()
        t.join(2)
        conn.rollback()
        assert out == {"status": 404}
    t.join()


def test_salir_en_un_ipad_no_cierra_los_demas(client, gate, worker):  # noqa: F811
    assert client.post("/api/v1/auth/logout", headers=worker["h"]).status_code == 204
    assert gate["door"](worker["h"]).status_code == 200


def test_los_trabajadores_no_ocupan_usuarios_del_plan_ni_salen_como_vendedores(client, gate, worker, db):  # noqa: F811
    assert worker["id"] not in [u["id"] for u in client.get("/api/v1/users", headers=gate["h"]).json()]
    from app.routers.platform import _staff_count
    from app.models import Tenant
    assert _staff_count(db, db.get(Tenant, gate["tid"])) == 1


# ---------- anular ----------
def test_anular_deja_de_contar_en_todas_partes_y_guarda_quien_fue(client, gate, worker, db):  # noqa: F811
    good, wrong = gate["entry"](gate["lopez"], 1), gate["entry"](gate["lopez"], 3)
    gate["sync"](good, wrong)
    for _ in range(2):  # repetirlo no cambia nada
        out = void(client, gate, wrong, h=worker["h"])
        assert out["voided"] == [wrong["id"]]
        assert [e["people"] for e in guest_of(out["door"], gate["lopez"])["entries"]] == [1]
    assert client.get(gate["base"] + "/rsvp-summary", headers=gate["h"]).json()["arrivals"]["people"] == 1
    assert client.get(gate["base"] + "/closure", headers=gate["h"]).json()["entered_persons"] == 1
    row = db.get(CheckIn, uuid.UUID(wrong["id"]))
    assert row.voided_at is not None and str(row.voided_by) == worker["id"]
    # la cola que se reenvía por una respuesta perdida no la revive
    r = gate["sync"](wrong)
    assert statuses(r) == [("SAVED", None)] and [e["people"] for e in guest_of(r.json()["door"], gate["lopez"])["entries"]] == [1]


def test_una_entrada_puede_llegar_ya_anulada(client, gate, db):  # noqa: F811
    e = gate["entry"](gate["lopez"], 2)
    r = client.post(gate["base"] + "/check-ins", json={"device_id": DEVICE, "entries": [e], "voids": [{"id": e["id"], "guest_id": e["guest_id"]}]}, headers=gate["h"])
    assert statuses(r) == [("SAVED", None)] and guest_of(r.json()["door"], gate["lopez"])["entries"] == []


def test_anular_un_id_repetido_solo_quita_al_invitado_correcto(client, gate):  # noqa: F811
    first = gate["entry"](gate["lopez"], 3)
    other = gate["entry"](gate["mateo"], 1, id=first["id"])
    gate["sync"](first, other)
    door = void(client, gate, other)["door"]
    assert [len(guest_of(door, g)["entries"]) for g in (gate["lopez"], gate["mateo"])] == [1, 0]


def test_no_se_anula_lo_de_otro_salon(client, gate, make_user, db):  # noqa: F811
    e = gate["entry"](gate["lopez"], 1)
    gate["sync"](e)
    user, other = make_user(role=UserRole.ADMIN)
    place = Location(tenant_id=user.tenant_id, name="Otro")
    db.add(place)
    db.commit()
    theirs = make_event(db, user.tenant_id, str(place.id))  # su evento, con la entrada ajena
    voids = [{"id": e["id"], "guest_id": e["guest_id"]}]
    assert client.post(gate["base"] + "/check-ins", json={"device_id": DEVICE, "entries": [], "voids": voids}, headers=other).status_code == 404
    assert client.post(f"/api/v1/events/{theirs.id}/check-ins", json={"device_id": DEVICE, "entries": [], "voids": voids}, headers=other).status_code == 200
    assert db.scalar(select(CheckIn.voided_at)) is None


def test_anular_descongela_la_respuesta(client, gate):  # noqa: F811
    e, url = gate["entry"](gate["lopez"], 1), f"{gate['base']}/guests/{gate['lopez']}"
    gate["sync"](e)
    assert client.patch(url, json={"party_size": 5, "menu_counts": {"RES": 5}}, headers=gate["h"]).status_code == 422
    void(client, gate, e)
    assert client.patch(url, json={"party_size": 5, "menu_counts": {"RES": 5}}, headers=gate["h"]).status_code == 200


# ---------- entrar cuenta como confirmado ----------
def test_quien_entra_sin_haber_confirmado_cuenta_como_confirmado(client, gate, db):  # noqa: F811
    def counts():
        people = client.get(gate["base"] + "/rsvp-summary", headers=gate["h"]).json()["people"]
        listed = [g["first_name"] for g in client.get(gate["base"] + "/guests?status=CONFIRMED", headers=gate["h"]).json()]
        return people["confirmed"], people["pending"], client.get(gate["base"] + "/closure", headers=gate["h"]).json()["confirmed_persons"], len(listed)
    before = counts()
    e = gate["entry"](gate["mateo"], 1, method="MANUAL")
    gate["sync"](e)
    assert counts() == (before[0] + 1, before[1] - 1, before[2] + 1, before[3] + 1)
    row = next(g for g in client.get(gate["base"] + "/guests", headers=gate["h"]).json() if g["id"] == gate["mateo"])
    assert (row["rsvp_status"], row["entered"]) == ("PENDING", 1)
    void(client, gate, e)
    assert counts() == before


def test_quien_declino_y_entro_ocupa_su_lugar_en_la_mesa(client, gate, db):  # noqa: F811
    guest = db.get(Guest, uuid.UUID(gate["mateo"]))
    guest.rsvp_status = RsvpStatus.DECLINED
    db.commit()
    without = lambda: client.get(gate["base"] + "/rsvp-summary", headers=gate["h"]).json()["people"]["without_table"]  # noqa: E731
    before = without()
    gate["sync"](gate["entry"](gate["mateo"], 1, method="MANUAL"))
    assert without() == before + guest.party_size
    guest.table_id = db.get(Guest, uuid.UUID(gate["lopez"])).table_id
    db.commit()
    assert event_tables.seated_people(db, uuid.UUID(gate["eid"]))[guest.table_id] == 4 + guest.party_size


def test_el_croquis_cuenta_a_quien_declino_y_entro(client, gate, db):  # noqa: F811
    """B02 · cupo de la mesa y acomodo automático; al anular su entrada deja de ocupar lugar."""
    guest = db.get(Guest, uuid.UUID(gate["mateo"]))
    guest.rsvp_status, guest.table_id = RsvpStatus.DECLINED, None
    full = db.get(EventTable, db.get(Guest, uuid.UUID(gate["lopez"])).table_id)
    full.seats, full.shape, full.rotation_deg = 4, TableShape.ROUND, 0
    full.x_m = full.y_m = full.length_m = full.width_m = 1
    db.commit()
    seat = lambda: client.post(gate["base"] + "/layout/seating", json={"guest_ids": [gate["mateo"]], "table_number": full.number}, headers=gate["h"])  # noqa: E731
    e = gate["entry"](gate["mateo"], method="MANUAL")
    gate["sync"](e)
    r = seat()
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "TABLE_FULL")
    assert client.post(gate["base"] + "/layout/auto-seat", headers=gate["h"]).json()["unassigned_people"] >= guest.party_size
    void(client, gate, e)
    assert seat().status_code == 200


def test_la_encuesta_tambien_le_llega_a_quien_entro_sin_confirmar(client, gate, db):  # noqa: F811
    surveyed = lambda: uuid.UUID(gate["mateo"]) in _surveyed_guests(db, db.get(Event, uuid.UUID(gate["eid"])), None)  # noqa: E731
    row = db.get(Guest, uuid.UUID(gate["mateo"]))
    row.phone = row.phone or "+528115550099"
    db.commit()
    assert not surveyed()
    e = gate["entry"](gate["mateo"], 1, method="MANUAL")
    gate["sync"](e)
    assert surveyed()
    void(client, gate, e)
    assert not surveyed()


# ---------- mesa del pase enviado ----------
def sent_pass(client, gate, db, **drawn):  # noqa: F811
    inv = db.scalar(select(Invitation).where(Invitation.guest_id == uuid.UUID(gate["lopez"])))
    guest_tools.authorize_guest_message(db, gate["tid"], {"purpose": "PASS", "invitation_id": str(inv.id), "qr_code_hash": inv.qr_code_hash, **drawn})
    db.commit()


def test_mover_de_mesa_antes_del_evento_ofrece_reenviar_y_el_dia_del_evento_no(client, gate, db, monkeypatch):  # noqa: F811
    today = gate["now"]
    monkeypatch.setattr(clock, "now_utc", lambda: today - timedelta(days=3))
    sent_pass(client, gate, db)
    outdated = lambda: client.get(gate["base"] + "/rsvp-summary", headers=gate["h"]).json()["outdated_passes"]  # noqa: E731
    assert outdated() == []
    url = f"{gate['base']}/guests/{gate['lopez']}"
    assert client.patch(url, json={"table_number": 5}, headers=gate["h"]).json()["pass_outdated"] is True
    assert outdated() == [{"guest_id": gate["lopez"], "first_name": "Familia López", "pass_table": 8, "table_number": 5}]
    assert client.patch(url, json={"table_number": None}, headers=gate["h"]).json()["pass_outdated"] is False  # sin mesa no hay nada nuevo que decir
    client.patch(url, json={"table_number": 5}, headers=gate["h"])
    monkeypatch.setattr(clock, "now_utc", lambda: today)
    assert outdated() == []
    monkeypatch.setattr(clock, "now_utc", lambda: today - timedelta(days=3))
    sent_pass(client, gate, db)  # reenviado
    assert outdated() == []


def test_vale_la_mesa_que_se_dibujo_aunque_cambie_mientras_sale_el_pase(client, gate, db, monkeypatch):  # noqa: F811
    today = gate["now"]
    monkeypatch.setattr(clock, "now_utc", lambda: today - timedelta(days=3))
    client.patch(f"{gate['base']}/guests/{gate['lopez']}", json={"table_number": 5}, headers=gate["h"])
    sent_pass(client, gate, db, pass_table=8)
    assert [p["pass_table"] for p in client.get(gate["base"] + "/rsvp-summary", headers=gate["h"]).json()["outdated_passes"]] == [8]


def test_al_confirmar_por_whatsapp_el_broker_sabe_que_mesa_lleva_el_pase(client, gate, db):  # noqa: F811
    inv = db.scalar(select(Invitation).where(Invitation.guest_id == uuid.UUID(gate["lopez"])))
    out = tap(client, {"tid": gate["tid"]}, db.get(Guest, inv.guest_id).phone, f"rsvp:si:{inv.id}").json()
    assert (out["qr_code_hash"], out["pass_table"]) == (inv.qr_code_hash, 8)


def test_reenviar_por_cambio_de_mesa_cuesta_un_mensaje(client, gate, db):  # noqa: F811
    send = lambda: client.post(f"{gate['base']}/guests/{gate['lopez']}/pass", headers=gate["h"])  # noqa: E731
    place = db.get(Location, db.get(Event, uuid.UUID(gate["eid"])).location_id)
    place.lat, place.lng = 25.67, -100.31
    db.commit()
    gate["jobs"].clear()
    assert send().status_code == 200
    first = gate["jobs"][-1]
    assert (first["pass_table"], [list(m)[0] for m in first["messages"]]) == (8, ["image", "location"])
    sent_pass(client, gate, db)
    assert send().status_code == 200
    assert [list(m)[0] for m in gate["jobs"][-1]["messages"]] == ["image"]


# ---------- reglas del salón ----------
def test_el_salon_pone_su_maximo_de_pases(client, gate, db):  # noqa: F811
    rules = client.get("/api/v1/business-rules", headers=gate["h"]).json()
    assert (rules.pop("updated_at") and rules["max_party_size"], rules["warn_over_capacity"]) == (20, True)
    assert client.put("/api/v1/business-rules", json={**rules, "max_party_size": 21}, headers=gate["h"]).status_code == 422
    assert client.put("/api/v1/business-rules", json={**rules, "max_party_size": 3}, headers=gate["h"]).status_code == 200
    url = f"{gate['base']}/guests/{gate['lopez']}"
    r = client.patch(url, json={"party_size": 5, "menu_counts": {"RES": 5}}, headers=gate["h"])
    assert (r.status_code, r.json()["detail"]["code"]) == (422, "PARTY_TOO_LARGE")
    assert client.patch(url, json={"party_size": 4, "menu_counts": {"RES": 4}}, headers=gate["h"]).status_code == 200  # la que ya tenía 4 se queda
    r = client.post(gate["base"] + "/guests/import", files={"file": ("l.xlsx", xlsx([["Ana", "8112340001", None, None, 4]]))}, headers=gate["h"])
    assert (r.status_code, r.json()["detail"]["errors"][0]["code"], r.json()["detail"]["max_party_size"]) == (422, "BAD_PARTY_SIZE", 3)


def test_importar_mas_gente_que_el_aforo_avisa_y_se_puede_apagar(client, gate, db):  # noqa: F811
    event = db.get(Event, uuid.UUID(gate["eid"]))
    event.max_capacity = 10
    db.commit()
    load = lambda phone: client.post(gate["base"] + "/guests/import", files={"file": ("l.xlsx", xlsx([["Ana", phone, None, None, 15]]))}, headers=gate["h"]).json()  # noqa: E731
    first = load("8112340001")
    assert first["imported"] == 1 and first["over_capacity"]["people"] >= 19 and first["over_capacity"]["limit"] >= 10
    rules = client.get("/api/v1/business-rules", headers=gate["h"]).json()
    client.put("/api/v1/business-rules", json={**rules, "warn_over_capacity": False}, headers=gate["h"])
    assert load("8112340002")["over_capacity"] is None


def test_0032_ida_y_vuelta_con_datos(client, gate, worker, db):  # noqa: F811
    sent_pass(client, gate, db)
    good, wrong = gate["entry"](gate["lopez"], 1), gate["entry"](gate["lopez"], 2)
    gate["sync"](good, wrong, h=worker["h"])
    void(client, gate, wrong)
    db.close()
    try:
        command.downgrade(_cfg(), "0031")
        command.upgrade(_cfg(), "head")
        with engine.connect() as conn:
            assert conn.execute(text("SELECT i.pass_table_number, count(c.id) FROM invitations i JOIN guests g ON g.id = i.guest_id LEFT JOIN check_ins c "
                                     "ON c.guest_id = g.id WHERE i.pass_sent_at IS NOT NULL GROUP BY 1")).all() == [(8, 1)]  # la anulada no revive
            assert conn.scalar(text("SELECT count(*) FROM users WHERE role = 'WORKER'")) == 0
    finally:
        command.upgrade(_cfg(), "head")
