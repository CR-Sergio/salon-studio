"""El seed de desarrollo corre sobre una base vacía y es repetible."""
from sqlalchemy import func, select

from app import seed
from decimal import Decimal

from app.models import Appointment, Coupon, DecorationCatalog, Event, Lead, LeadStage, Location, Payment, Quotation


def test_seed_completo_y_repetible(db):
    seed.run()
    seed.run()  # la segunda vez no duplica
    count = lambda m: db.scalar(select(func.count()).select_from(m))
    assert (count(Lead), count(Location), count(DecorationCatalog), count(Appointment)) == (10, 2, 16, 3)
    assert (count(Coupon), count(Quotation), count(Event), count(Payment)) == (2, 4, 2, 2)
    q = db.scalar(select(Quotation).where(Quotation.quote_number == "COT-0001"))
    assert (q.subtotal, q.discount_amount) == (Decimal("428500.00"), Decimal("15840.00"))  # conceptos de A06 · P-21
    won = db.scalars(select(Lead.first_name).where(Lead.stage == LeadStage.WON)).all()
    assert sorted(won) == ["Fernanda Garza", "Lucía Canales"]  # anticipo → WON (Operativo §2.3)
    assert all(p.startswith("+52") for p in db.scalars(select(Lead.phone)))
