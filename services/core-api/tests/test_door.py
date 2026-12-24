"""Fase 4 · recepción (Operativo §2.5 y §4 · D01-D03 · FASE4_DISENO §5): lista para la puerta, cola de entradas y lo que cambia al entrar alguien."""
import uuid
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError

from app import clock, modules
from app.db import engine
from app.models import CheckIn, Event, EventStatus, Guest, RsvpStatus, Tenant, UserRole
from app.routers import events as events_router
from tests.test_sprint11 import LOPEZ, env, make_event, setup_guests  # noqa: F401

DEVICE = str(uuid.uuid4())


@pytest.fixture
def gate(client, env, db, monkeypatch):  # noqa: F811
    """Hoy es el evento, a las 20:00 del salón. La familia López (4 pases) confirmó; Mateo no ha contestado."""
    guests = {g["first_name"]: g for g in setup_guests(client, env)}
    lopez, mateo = guests["Familia López"], guests["Mateo Aréchiga"]
    r = client.post(f"/api/v1/events/{env['eid']}/guests/{lopez['id']}/rsvp", json={"action": "CONFIRM", "dish": "RES"}, headers=env["h"])
    assert r.status_code == 200, r.text
    zone = ZoneInfo(db.scalar(select(Tenant.timezone).where(Tenant.id == env["tid"])))
    now = datetime.combine(env["ev"].event_date, time(20), zone)
    monkeypatch.setattr(clock, "now_utc", lambda: now)
    base = f"/api/v1/events/{env['eid']}"

    def entry(guest_id, people=1, **over):
        return {"id": str(uuid.uuid4()), "guest_id": guest_id, "people": people, "method": "QR", "gate": "Acceso principal", "entered_at": now.isoformat(), **over}

    env.update(lopez=lopez["id"], mateo=mateo["id"], now=now, base=base, entry=entry,
               door=lambda h=None: client.get(base + "/door", headers=h or env["h"]),
               sync=lambda *entries, h=None: client.post(base + "/check-ins", json={"device_id": DEVICE, "entries": list(entries)}, headers=h or env["h"]))
    return env


def statuses(r):
    assert r.status_code == 200, r.text
    return [(x["status"], x["reason"]) for x in r.json()["results"]]


def guest_of(door, guest_id):
    return next(g for g in door["guests"] if g["id"] == guest_id)


def test_la_lista_trae_lo_necesario_para_validar_sin_red(gate, db):
    door = gate["door"]().json()
    assert door["public_key"] == db.scalar(select(Tenant.pass_public_key).where(Tenant.id == gate["tid"]))
    lopez, mateo = guest_of(door, gate["lopez"]), guest_of(door, gate["mateo"])
    assert (lopez["party_size"], lopez["table"], lopez["menu"], lopez["entries"]) == (4, 8, "Res ×4", [])
    assert len(lopez["qr_code_hash"]) == 64
    assert (mateo["rsvp_status"], mateo["qr_code_hash"]) == ("PENDING", None)


def test_la_lista_no_lleva_telefonos(gate):
    assert LOPEZ not in gate["door"]().text and "1234 5678" not in gate["door"]().text


def test_reenviar_la_cola_no_duplica(gate, db):
    entry = gate["entry"](gate["lopez"], 3)
    assert statuses(gate["sync"](entry)) == [("SAVED", None)]
    r = gate["sync"](entry, gate["entry"](gate["lopez"], 1))
    assert statuses(r) == [("SAVED", None), ("SAVED", None)]
    assert [e["people"] for e in guest_of(r.json()["door"], gate["lopez"])["entries"]] in ([3, 1], [1, 3])
    assert db.scalar(select(func.sum(CheckIn.people))) == 4


def test_un_id_repetido_para_otro_invitado_no_pierde_la_entrada(gate, db):
    first = gate["entry"](gate["lopez"], 3)
    other = gate["entry"](gate["mateo"], 1, id=first["id"])
    for _ in range(2):  # reenviar tampoco la duplica
        r = gate["sync"](first, other)
        assert statuses(r) == [("SAVED", None), ("SAVED", None)]
        assert [[e["people"] for e in guest_of(r.json()["door"], g)["entries"]] for g in (gate["lopez"], gate["mateo"])] == [[3], [1]]


def test_dos_telefonos_sin_red_se_registran_y_el_exceso_se_ve_en_b01(client, gate):
    gate["sync"](gate["entry"](gate["lopez"], 4), gate["entry"](gate["lopez"], 4, gate="Jardín"))
    arrivals = client.get(gate["base"] + "/rsvp-summary", headers=gate["host_h"]).json()["arrivals"]
    assert arrivals["people"] == 8
    assert [(r["first_name"], r["people"], r["party_size"], r["table_number"]) for r in arrivals["over_party"]] == [("Familia López", 8, 4, 8)]
    assert arrivals["latest"] == arrivals["over_party"]


def test_una_entrada_mala_no_detiene_la_cola(gate, db, client):
    other = make_event(db, gate["tid"], gate["loc"]["id"], days=60, title="Otra boda")
    stranger = Guest(event_id=other.id, first_name="De otra boda", party_size=1)
    db.add(stranger)
    db.commit()
    r = gate["sync"](gate["entry"](str(stranger.id)), gate["entry"](gate["lopez"], entered_at=(gate["now"] - timedelta(days=1)).isoformat()), gate["entry"](gate["mateo"], method="MANUAL"))
    assert statuses(r) == [("REJECTED", "UNKNOWN_GUEST"), ("REJECTED", "EVENT_NOT_TODAY"), ("SAVED", None)]


def test_el_reloj_adelantado_del_telefono_no_registra_el_futuro(gate, db):
    gate["sync"](gate["entry"](gate["lopez"], entered_at=(gate["now"] + timedelta(hours=5)).isoformat()))
    assert db.scalar(select(CheckIn.entered_at)) == gate["now"]


def test_despues_de_entrar_se_congela_la_respuesta(client, gate, db):
    invited = db.scalar(select(Guest).where(Guest.id == uuid.UUID(gate["lopez"])))
    gate["sync"](gate["entry"](gate["lopez"], 1))
    r = client.patch(f"{gate['base']}/guests/{gate['lopez']}", json={"party_size": 2, "menu_counts": {"RES": 2}}, headers=gate["h"])
    assert r.json()["detail"]["code"] == "ALREADY_CHECKED_IN"
    client.post(f"{gate['base']}/guests/{gate['lopez']}/rsvp", json={"action": "DECLINE"}, headers=gate["h"])
    db.refresh(invited)
    assert (invited.rsvp_status, invited.party_size) == (RsvpStatus.CONFIRMED, 4)
    assert client.patch(f"{gate['base']}/guests/{gate['lopez']}", json={"table_number": 3}, headers=gate["h"]).json()["table_number"] == 3


def test_evento_cancelado_no_baja_pases_ni_registra(gate, db):
    db.execute(update(Event).where(Event.id == gate["ev"].id).values(status=EventStatus.CANCELLED, cancelled_at=gate["now"]))
    db.commit()
    assert gate["door"]().json()["guests"] == []
    assert statuses(gate["sync"](gate["entry"](gate["lopez"]))) == [("REJECTED", "EVENT_CANCELLED")]


def test_la_cola_que_llega_tras_el_cierre_si_se_guarda(gate, db):
    db.execute(update(Event).where(Event.id == gate["ev"].id).values(status=EventStatus.CLOSED, closed_at=gate["now"], closure_json={}, survey_due_at=gate["now"]))
    db.commit()
    assert statuses(gate["sync"](gate["entry"](gate["lopez"]))) == [("SAVED", None)]


def test_el_cierre_propone_la_asistencia_de_la_puerta(client, gate):
    gate["sync"](gate["entry"](gate["lopez"], 3), gate["entry"](gate["mateo"], 1, method="MANUAL"))
    assert client.get(gate["base"] + "/closure", headers=gate["h"]).json()["entered_persons"] == 4


@pytest.mark.parametrize("bad", [{"people": 0}, {"people": 21}, {"gate": " "}, {"entered_at": "2026-12-24T20:00:00"}, {"method": "FACE"}, {"gate": "a\u0000"}])
def test_datos_imposibles(gate, bad):
    assert gate["sync"](gate["entry"](gate["lopez"], **bad)).status_code == 422


def test_un_telefono_sin_fecha_no_detiene_la_cola(gate):
    assert statuses(gate["sync"](gate["entry"](gate["lopez"], entered_at="0001-01-01T00:00:00Z"))) == [("REJECTED", "EVENT_NOT_TODAY")]


def test_quien_declina_deja_de_tener_pase_en_la_lista(client, gate):
    client.post(f"{gate['base']}/guests/{gate['lopez']}/rsvp", json={"action": "DECLINE"}, headers=gate["h"])
    assert guest_of(gate["door"]().json(), gate["lopez"])["qr_code_hash"] is None


def test_un_lote_enorme_se_rechaza(gate):
    assert gate["sync"](*[gate["entry"](gate["lopez"]) for _ in range(201)]).status_code == 422


def test_quien_entro_a_mano_sin_confirmar_no_oye_hablar_de_un_pase(client, gate):
    gate["sync"](gate["entry"](gate["mateo"], method="MANUAL"))
    r = client.post(f"{gate['base']}/guests/{gate['mateo']}/rsvp", json={"action": "CONFIRM", "dish": "RES"}, headers=gate["h"])
    assert r.json()["detail"] == {"code": "ALREADY_CHECKED_IN", "message": "Alguien de tu grupo ya entró al evento. Los demás pueden dar su nombre en la entrada."}


def test_no_se_cierra_con_una_asistencia_que_ya_cambio(client, gate):
    gate["sync"](gate["entry"](gate["lopez"], 2))
    close = lambda seen: client.post(gate["base"] + "/close", json={"attendance": 2, "entered_persons": seen}, headers=gate["h"])  # noqa: E731
    gate["sync"](gate["entry"](gate["lopez"], 2))
    r = close(2)
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "ARRIVALS_CHANGED")
    assert close(4).status_code == 200


def test_solo_el_personal_del_mismo_salon(gate, make_user, monkeypatch):
    _, other = make_user(role=UserRole.ADMIN)
    assert gate["door"](gate["host_h"]).status_code == 403
    assert gate["sync"](h=gate["host_h"]).status_code == 403
    assert gate["door"](other).status_code == 404
    assert gate["sync"](gate["entry"](gate["lopez"]), h=other).status_code == 404
    monkeypatch.setattr(modules, "FEATURES_DISABLED", {"CHECKIN_QR"})
    assert gate["door"]().status_code == 403


def test_la_base_no_acepta_una_entrada_de_cero_ni_de_mas_de_20(gate, db):  # migración 0031
    gate["sync"](gate["entry"](gate["lopez"]))
    for people in (0, 21):
        with pytest.raises(IntegrityError):
            db.execute(text(f"UPDATE check_ins SET people = {people}"))
        db.rollback()


def test_el_pase_no_ocupa_una_conexion_mientras_contesta_el_broker(client, gate, monkeypatch):
    busy = []

    def broker(path, payload, **_):
        busy.append(engine.pool.checkedout())
        return httpx.Response(200, json={"ok": True})

    monkeypatch.setattr(events_router, "_signed_post", broker)
    before = engine.pool.checkedout()
    assert client.post(f"{gate['base']}/guests/{gate['lopez']}/pass", headers=gate["h"]).status_code == 200
    assert client.post(f"{gate['base']}/guests/{gate['mateo']}/rsvp", json={"action": "CONFIRM", "dish": "RES"}, headers=gate["h"]).status_code == 200
    assert busy == [before, before]


def test_el_evento_dice_la_zona_del_salon(client, gate, db):
    """La app de recepción marca «Hoy» con ella, no con la del teléfono."""
    zone = db.scalar(select(Tenant.timezone).where(Tenant.id == gate["tid"]))
    assert {e["timezone"] for e in client.get("/api/v1/events", headers=gate["h"]).json()} == {zone}
