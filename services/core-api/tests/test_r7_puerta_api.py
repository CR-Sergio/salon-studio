"""Issue #133 · puerta (Operativo §2.5 y §4 · FASE4_DISENO §5): hasta cuándo vale una entrada y la lista comprimida."""
from datetime import datetime, time, timedelta

from app import clock
from tests.test_door import gate, statuses  # noqa: F401
from tests.test_sprint11 import env  # noqa: F401


def test_solo_valen_las_entradas_hasta_el_dia_siguiente_al_evento(gate, monkeypatch):  # noqa: F811
    monkeypatch.setattr(clock, "now_utc", lambda: gate["now"] + timedelta(days=5))

    def at(days, hour):
        return datetime.combine(gate["ev"].event_date + timedelta(days=days), time(*hour), gate["now"].tzinfo).isoformat()

    r = gate["sync"](gate["entry"](gate["lopez"], entered_at=at(2, (0, 0))),
                     gate["entry"](gate["lopez"], entered_at=at(5, (20, 0))),
                     gate["entry"](gate["lopez"], entered_at=at(1, (23, 59))),
                     gate["entry"](gate["mateo"], entered_at=at(0, (20, 0))))
    assert statuses(r) == [("REJECTED", "EVENT_NOT_TODAY")] * 2 + [("SAVED", None)] * 2


def test_la_puerta_baja_comprimida(gate):  # noqa: F811
    for r in (gate["door"](), gate["sync"](gate["entry"](gate["lopez"]))):
        assert r.headers.get("content-encoding") == "gzip", len(r.content)
