"""El seed de desarrollo corre sobre una base vacía y es repetible."""
from sqlalchemy import func, select

from app import seed
from decimal import Decimal

from app.models import Appointment, Coupon, DecorationCatalog, Lead, Location, Quotation


def test_seed_completo_y_repetible(db):
    seed.run()
    seed.run()  # la segunda vez no duplica
    count = lambda m: db.scalar(select(func.count()).select_from(m))
    assert (count(Lead), count(Location), count(DecorationCatalog), count(Appointment)) == (10, 2, 16, 3)
    assert (count(Coupon), count(Quotation)) == (2, 1)
    q = db.scalar(select(Quotation))
    assert (q.subtotal, q.discount_amount) == (Decimal("428500.00"), Decimal("15840.00"))  # conceptos de A06 · P-21
    assert all(p.startswith("+52") for p in db.scalars(select(Lead.phone)))
