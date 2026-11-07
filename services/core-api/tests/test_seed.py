"""El seed de desarrollo corre sobre una base vacía y es repetible."""
from sqlalchemy import func, select

from app import seed
from decimal import Decimal

from app.models import Appointment, Coupon, DecorationCatalog, Event, Lead, LeadStage, Location, Payment, Quotation


def test_seed_completo_y_repetible(db):
    seed.run()
    seed.run()  # la segunda vez no duplica
    count = lambda m: db.scalar(select(func.count()).select_from(m))
    assert (count(Lead), count(Location), count(DecorationCatalog), count(Appointment)) == (10, 2, 20, 3)  # 16 + 4 muestras de Vestir (07/11/2026)
    assert (count(Coupon), count(Quotation), count(Event), count(Payment)) == (2, 4, 2, 2)
    q = db.scalar(select(Quotation).where(Quotation.quote_number == "COT-0001"))
    assert (q.subtotal, q.discount_amount) == (Decimal("428500.00"), Decimal("15840.00"))  # conceptos de A06 · P-21
    won = db.scalars(select(Lead.first_name).where(Lead.stage == LeadStage.WON)).all()
    assert sorted(won) == ["Fernanda Garza", "Lucía Canales"]  # anticipo → WON (Operativo §2.3)
    assert all(p.startswith("+52") for p in db.scalars(select(Lead.phone)))
    # Sprint 6: texturas de A08 para los insumos que el mockup muestra (los demás sin textura: el render lo avisa)
    textured = db.scalars(select(DecorationCatalog.sku).where(DecorationCatalog.texture_sample_url.is_not(None))).all()
    assert sorted(textured) == sorted([*seed.A08_TEXTURES, *(i[2] for i in seed.VESTIR_ITEMS)])  # + muestras de Vestir
