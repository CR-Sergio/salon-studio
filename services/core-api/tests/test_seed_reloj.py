"""El seed de demo no se rompe con el paso del tiempo: sus fechas que se envían o confirman salen de "hoy" del salón (issue #9)."""
from datetime import datetime, timezone

import pytest
from sqlalchemy import func, select

from app import clock, seed
from app.models import Event, Quotation


@pytest.mark.parametrize("hoy", [datetime(2027, 2, 1, 18, 0, tzinfo=timezone.utc), datetime(2027, 4, 1, 18, 0, tzinfo=timezone.utc)])
def test_el_seed_corre_con_el_reloj_adelantado(db, monkeypatch, hoy):
    monkeypatch.setattr(clock, "now_utc", lambda: hoy)
    seed.run()
    assert db.scalar(select(func.count()).select_from(Quotation)) == 4
    assert db.scalar(select(func.count()).select_from(Event)) == 2
