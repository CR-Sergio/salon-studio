"""Fase 4 · candados del croquis y de la puerta (FASE4_DISENO §4 y §5; Q20): lo que pasa cuando dos personas trabajan a la vez."""
import threading
import time
import uuid

from sqlalchemy import select, update

from app.clock import now_utc
from app.db import SessionLocal
from app.event_tables import lock_layout
from app.models import Event, EventLayout, EventStatus, EventTable, Guest, RsvpStatus
from app.routers import events as events_router, guest_tools, layout as layout_router
from tests.test_door import gate  # noqa: F401
from tests.test_layout import b02, table  # noqa: F401
from tests.test_sprint11 import env, setup_guests, xlsx  # noqa: F401


def together(*calls):
    out: dict[int, int] = {}

    def run(i, call):
        try:
            out[i] = call()
        except Exception as e:  # el cliente de pruebas relanza lo que en producción sería un 500
            out[i] = repr(e)

    threads = [threading.Thread(target=run, args=(i, call)) for i, call in enumerate(calls)]
    [t.start() for t in threads]
    [t.join(20) for t in threads]
    return [out.get(i, "sin respuesta") for i in range(len(calls))]


def _paused_import(client, env, monkeypatch):  # noqa: F811
    """Una importación que se detiene justo después de crear la mesa 5."""
    real, reached = events_router.table_id, threading.Event()

    def slow(*args):
        created = real(*args)
        reached.set()
        time.sleep(0.5)
        return created

    monkeypatch.setattr(events_router, "table_id", slow)
    file = {"file": ("lista.xlsx", xlsx([["Zoe", "8112349999", None, 5, 2]]))}
    return reached, lambda: client.post(f"/api/v1/events/{env['eid']}/guests/import", files=file, headers=env["h"]).status_code


def test_importar_la_lista_mientras_alguien_crea_la_misma_mesa(client, b02, monkeypatch):  # noqa: F811
    b02["save"](0, [table(1)])
    reached, importing = _paused_import(client, b02, monkeypatch)
    assert together(importing, lambda: reached.wait(10) and b02["save"](1, [table(5)]).status_code) == [201, 200]
    assert {t["number"]: t["seated"] for t in b02["get"]()["tables"]} == {1: 0, 5: 2}


def test_importar_la_lista_mientras_alguien_quita_esa_mesa(client, b02, monkeypatch):  # noqa: F811
    b02["save"](0, [table(5)])
    reached, importing = _paused_import(client, b02, monkeypatch)
    assert together(importing, lambda: reached.wait(10) and b02["save"](1, [], removed=[5]).status_code) == [201, 409]


def test_asignar_por_grupo_y_enviar_invitaciones_no_se_traban(client, b02, db):  # noqa: F811
    setup_guests(client, b02, [[n, f"81 1111 111{i}", None, None, 1] for i, n in enumerate("ABC")])
    ids = sorted(db.scalars(select(Guest.id)))
    for guest_id, name in zip(ids, "CBA"):  # el envío los toma por nombre y el croquis por id: en orden contrario
        db.execute(update(Guest).where(Guest.id == guest_id).values(first_name=name))
    db.commit()
    b02["save"](0, [table(1)])
    with SessionLocal() as other:
        other.execute(select(Guest.id).where(Guest.id == ids[1]).with_for_update())

        def release():
            time.sleep(0.5)
            other.rollback()

        seat, send, _ = together(lambda: client.post(b02["url"] + "/auto-seat", headers=b02["h"]).status_code,
                                 lambda: client.post(f"/api/v1/events/{b02['eid']}/invitations/send", headers=b02["h"]).status_code, release)
    assert seat == 200 and "Deadlock" not in str(send)


def test_si_el_evento_se_cierra_mientras_se_guarda_el_croquis_no_cambia(b02, monkeypatch):  # noqa: F811
    b02["save"](0, [table(1)])
    real = layout_router.lock_layout

    def closed_meanwhile(db, event_id):
        with SessionLocal() as other:
            other.execute(update(Event).where(Event.id == event_id).values(status=EventStatus.CLOSED, closed_at=now_utc(), closure_json={}, survey_due_at=now_utc()))
            other.commit()
        return real(db, event_id)

    monkeypatch.setattr(layout_router, "lock_layout", closed_meanwhile)
    assert b02["save"](1, [table(2, 9)]).status_code == 409
    assert [t["number"] for t in b02["get"]()["tables"]] == [1]


def test_dos_filas_por_los_mismos_lugares_solo_entra_una(client, b02, db):  # noqa: F811
    setup_guests(client, b02, [["A", "81 1111 1111", None, None, 3], ["B", "81 1111 1112", None, None, 3]])
    b02["save"](0, [table(1, seats=4)])
    a, b = (str(i) for i in db.scalars(select(Guest.id)))
    for _ in range(5):
        b02["seat"]([a, b], None)
        assert sorted(together(lambda: b02["seat"]([a], 1).status_code, lambda: b02["seat"]([b], 1).status_code)) == [200, 409]


def test_la_entrada_espera_a_que_termine_una_respuesta_en_curso(gate):  # noqa: F811
    with SessionLocal() as other:  # Q20: "No podré asistir" queda antes o después de la primera entrada, nunca en medio
        other.execute(select(Guest.id).where(Guest.id == uuid.UUID(gate["lopez"])).with_for_update())
        started, order = time.monotonic(), []

        def release():
            time.sleep(0.4)
            order.append("respuesta")
            other.rollback()

        def enter():
            code = gate["sync"](gate["entry"](gate["lopez"])).status_code
            order.append("entrada")
            return code

        assert together(enter, release)[0] == 200
    assert order == ["respuesta", "entrada"] and time.monotonic() - started > 0.35


def _slowly(monkeypatch, module, name, before=False):
    """`name` se detiene medio segundo con los candados que ya tenía (`before`) o después de hacer su trabajo."""
    real, reached = getattr(module, name), threading.Event()

    def slow(*args):
        out = None if before else real(*args)
        reached.set()
        time.sleep(0.6)
        return real(*args) if before else out

    monkeypatch.setattr(module, name, slow)
    return reached


def _two_parties(client, env, db):  # noqa: F811
    setup_guests(client, env, [["A", "81 1111 1111", None, None, 3], ["B", "81 1111 1112", None, None, 3]])
    env["save"](0, [table(1, seats=4)])
    return [str(i) for i in db.scalars(select(Guest.id).order_by(Guest.first_name))]


def test_b03_y_el_croquis_no_dan_dos_veces_los_mismos_lugares(client, b02, db, monkeypatch):  # noqa: F811
    a, b = _two_parties(client, b02, db)
    reached = _slowly(monkeypatch, events_router, "check_seats")
    codes = together(lambda: client.patch(f"/api/v1/events/{b02['eid']}/guests/{a}", json={"table_number": 1}, headers=b02["h"]).status_code,
                     lambda: reached.wait(10) and b02["seat"]([b], 1).status_code)
    assert (codes, b02["get"]()["tables"][0]["seated"]) == ([200, 409], 3)


def test_quien_vuelve_a_confirmar_no_ocupa_el_lugar_que_estan_dando(client, b02, db, monkeypatch):  # noqa: F811
    a, b = _two_parties(client, b02, db)
    b02["seat"]([a], 1)
    db.execute(update(Guest).where(Guest.first_name == "A").values(rsvp_status=RsvpStatus.DECLINED))
    db.commit()
    reached = _slowly(monkeypatch, guest_tools, "leave_full_table")
    together(lambda: client.post(f"/api/v1/events/{b02['eid']}/guests/{a}/rsvp", json={"action": "CONFIRM", "dish": "RES"}, headers=b02["h"]).status_code,
             lambda: reached.wait(10) and b02["seat"]([b], 1).status_code)
    assert b02["get"]()["tables"][0]["seated"] == 3


def test_importar_mientras_se_guarda_el_croquis_no_se_traba(client, b02, monkeypatch):  # noqa: F811
    b02["save"](0, [table(1)])
    reached = _slowly(monkeypatch, layout_router, "share_event", before=True)
    file = {"file": ("lista.xlsx", xlsx([["Zoe", "8112349999", None, 5, 2]]))}
    assert together(lambda: b02["save"](1, [table(2, 9)]).status_code,
                    lambda: reached.wait(10) and client.post(f"/api/v1/events/{b02['eid']}/guests/import", files=file, headers=b02["h"]).status_code) == [200, 201]


def test_declinar_mientras_salen_las_invitaciones_no_se_traba(client, b02, db, monkeypatch):  # noqa: F811
    a, _ = _two_parties(client, b02, db)
    reached = _slowly(monkeypatch, guest_tools, "share_event", before=True)
    declined, sent = together(lambda: client.post(f"/api/v1/events/{b02['eid']}/guests/{a}/rsvp", json={"action": "DECLINE"}, headers=b02["h"]).status_code,
                              lambda: reached.wait(10) and client.post(f"/api/v1/events/{b02['eid']}/invitations/send", headers=b02["h"]).status_code)
    assert declined == 200 and "Deadlock" not in str(sent)


def test_quien_declina_con_mesa_justo_antes_de_tomar_su_fila_tambien_espera_al_croquis(client, b02, db, monkeypatch):  # noqa: F811
    """Volver a confirmar ocupa lugar en su mesa: ese cupo se revisa con el croquis tomado, aunque la primera lectura dijera que no hacía falta."""
    b02["save"](0, [table(1)])
    guest = Guest(event_id=uuid.UUID(str(b02["eid"])), first_name="Zoe", party_size=2)
    db.add(guest)
    db.flush()
    seat = db.scalar(select(EventTable.id).where(EventTable.event_id == guest.event_id, EventTable.number == 1))
    db.commit()
    real, calls = guest_tools.share_event, []

    def changed_meanwhile(session, event_id):
        if not calls:
            with SessionLocal() as other:
                other.execute(update(Guest).where(Guest.id == guest.id).values(rsvp_status=RsvpStatus.DECLINED, table_id=seat))
                other.commit()
        calls.append(1)
        return real(session, event_id)

    monkeypatch.setattr(guest_tools, "share_event", changed_meanwhile)
    with SessionLocal() as mine, SessionLocal() as other:
        locked, _ = guest_tools.lock_guest(mine, guest.id)
        assert (locked.rsvp_status, locked.table_id) == (RsvpStatus.DECLINED, seat)
        for key, value in ((EventLayout.event_id, guest.event_id), (Guest.id, guest.id)):
            assert other.scalar(select(key).where(key == value).with_for_update(skip_locked=True)) is None, f"{key} quedó sin candado"


def test_reconfirmar_no_se_traba_con_quien_ya_tiene_el_croquis(b02, db, monkeypatch):  # noqa: F811
    """Al descubrir que hace falta el croquis se suelta la fila: quien ya tiene el croquis puede estar esperándola."""
    b02["save"](0, [table(1)])
    guest = Guest(event_id=uuid.UUID(str(b02["eid"])), first_name="Zoe", party_size=2, table_id=db.scalar(select(EventTable.id)))
    db.add(guest)
    db.commit()
    real, calls, taken = guest_tools.share_event, [], threading.Event()

    def declined_meanwhile(session, event_id):
        if not calls:
            calls.append(1)
            with SessionLocal() as other:
                other.execute(update(Guest).where(Guest.id == guest.id).values(rsvp_status=RsvpStatus.DECLINED))
                other.commit()
            assert taken.wait(5)
        return real(session, event_id)

    monkeypatch.setattr(guest_tools, "share_event", declined_meanwhile)

    def rsvp():
        with SessionLocal() as mine:
            guest_tools.lock_guest(mine, guest.id)
            return "listo"

    def seating():
        with SessionLocal() as mine:
            lock_layout(mine, guest.event_id)
            taken.set()
            time.sleep(1)
            mine.scalar(select(Guest).where(Guest.id == guest.id).with_for_update())
            return "listo"

    assert together(rsvp, seating) == ["listo", "listo"]
