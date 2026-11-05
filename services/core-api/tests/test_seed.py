"""El seed de desarrollo corre sobre una base vacía y es repetible."""
from sqlalchemy import func, select

from app import seed
from app.models import Appointment, DecorationCatalog, Lead, Location


def test_seed_completo_y_repetible(db):
    seed.run()
    seed.run()  # la segunda vez no duplica
    count = lambda m: db.scalar(select(func.count()).select_from(m))
    assert (count(Lead), count(Location), count(DecorationCatalog), count(Appointment)) == (10, 2, 13, 3)
    assert all(p.startswith("+52") for p in db.scalars(select(Lead.phone)))
