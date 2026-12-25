"""#126 · Operativo §3.3 (boleta digital con resumen): si cambian los pases después de mandar el pase, se ofrece reenviarlo."""
import uuid
from datetime import timedelta

from sqlalchemy import select, text

from app import clock
from app.db import engine
from app.models import Guest, Invitation, Location, Event
from tests.test_door import gate  # noqa: F401
from tests.test_migrations import _cfg, command
from tests.test_sprint11 import env, tap  # noqa: F401
from tests.test_trabajador_y_anular import sent_pass


def before_event(monkeypatch, gate):  # noqa: F811
    today = gate["now"]
    monkeypatch.setattr(clock, "now_utc", lambda: today - timedelta(days=3))


def summary(client, gate):  # noqa: F811
    return client.get(gate["base"] + "/rsvp-summary", headers=gate["h"]).json()["outdated_passes"]


def passes_to(client, gate, n):  # noqa: F811
    return client.patch(f"{gate['base']}/guests/{gate['lopez']}", json={"party_size": n, "menu_counts": {"RES": n}}, headers=gate["h"]).json()


def test_cambiar_los_pases_despues_del_pase_ofrece_reenviarlo(client, gate, db, monkeypatch):  # noqa: F811
    before_event(monkeypatch, gate)
    sent_pass(client, gate, db)
    assert passes_to(client, gate, 2)["pass_outdated"] is True
    assert summary(client, gate) == [{"guest_id": gate["lopez"], "first_name": "Familia López", "pass_table": 8, "table_number": 8,
                                      "pass_party_size": 4, "party_size": 2}]
    assert passes_to(client, gate, 4)["pass_outdated"] is False  # otra vez lo que dice el pase


def test_sin_mesa_el_cambio_de_pases_tambien_avisa(client, gate, db, monkeypatch):  # noqa: F811
    before_event(monkeypatch, gate)
    client.patch(f"{gate['base']}/guests/{gate['lopez']}", json={"table_number": None}, headers=gate["h"])
    sent_pass(client, gate, db)
    assert passes_to(client, gate, 2)["pass_party_outdated"] is True
    assert [p["table_number"] for p in summary(client, gate)] == [None]


def test_reenviar_lleva_los_pases_que_se_dibujaron(client, gate, db, monkeypatch):  # noqa: F811
    before_event(monkeypatch, gate)
    place = db.get(Location, db.get(Event, uuid.UUID(gate["eid"])).location_id)
    place.lat, place.lng = 25.67, -100.31
    db.commit()
    sent_pass(client, gate, db)
    passes_to(client, gate, 2)
    gate["jobs"].clear()
    assert client.post(f"{gate['base']}/guests/{gate['lopez']}/pass", headers=gate["h"]).status_code == 200
    job = gate["jobs"][-1]
    assert job["pass_party_size"] == 2
    passes_to(client, gate, 3)  # cambia mientras sale: vale lo que se dibujó
    sent_pass(client, gate, db, pass_table=job["pass_table"], pass_party_size=job["pass_party_size"])
    assert [(p["pass_party_size"], p["party_size"]) for p in summary(client, gate)] == [(2, 3)]


def test_al_confirmar_por_whatsapp_el_broker_sabe_cuantos_pases_lleva(client, gate, db):  # noqa: F811
    inv = db.scalar(select(Invitation).where(Invitation.guest_id == uuid.UUID(gate["lopez"])))
    out = tap(client, {"tid": gate["tid"]}, db.get(Guest, inv.guest_id).phone, f"rsvp:si:{inv.id}").json()
    assert out["pass_party_size"] == 4


def test_de_un_pase_ya_enviado_no_se_inventa_cuantos_decia(client, gate, db, monkeypatch):  # noqa: F811
    before_event(monkeypatch, gate)
    sent_pass(client, gate, db)
    db.close()
    try:
        command.downgrade(_cfg(), "0032")
        command.upgrade(_cfg(), "head")
        with engine.connect() as conn:
            assert conn.execute(text("SELECT DISTINCT pass_party_size FROM invitations WHERE pass_sent_at IS NOT NULL")).all() == [(None,)]
    finally:
        command.upgrade(_cfg(), "head")
    assert passes_to(client, gate, 2)["pass_outdated"] is False
    assert summary(client, gate) == []
