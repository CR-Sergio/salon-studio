"""Fix #50 · check-availability dice las horas que le quedan al apartado vigente del mismo lead (Operativo §3.1)."""
from datetime import timedelta

from app import clock
from tests.test_horas_de_apartado import _horas
from tests.test_sprint10 import DAY, _c01, env, tool  # noqa: F401  (fixture)


def test_disponibilidad_dice_las_horas_que_le_quedan_al_apartado_del_lead(client, env, monkeypatch):
    _horas(client, env, 6)
    lead = _c01(client, env)
    tool(client, "hold-date", env["tid"], lead_id=lead["lead_id"], date=DAY, location_id=env["loc"]["id"])
    later = clock.now_utc() + timedelta(hours=5)
    monkeypatch.setattr(clock, "now_utc", lambda: later)
    avail = tool(client, "check-availability", env["tid"], date=DAY, guest_count=250, lead_id=lead["lead_id"]).json()
    assert [f["name"] for f in avail["free"]] == ["Salón Gran Imperial"]
    assert avail["hold_hours"] == 1


def test_sin_apartado_propio_la_disponibilidad_da_las_horas_de_la_regla(client, env):
    _horas(client, env, 6)
    lead = _c01(client, env)
    avail = tool(client, "check-availability", env["tid"], date=DAY, guest_count=250, lead_id=lead["lead_id"]).json()
    assert avail["hold_hours"] == 6
