"""Lo pagado y lo reembolsado de una cotización (P-16, P-42). Un REFUND nunca resta ni suma a lo pagado: va aparte."""
from decimal import Decimal
from typing import Iterable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Payment, PaymentKind

RECEIVED = Payment.kind != PaymentKind.REFUND
ZERO = Decimal("0.00")


def paid_total(payments: Iterable[Payment]) -> Decimal:
    return sum((p.amount for p in payments if p.kind != PaymentKind.REFUND), ZERO)


def refunded_total(payments: Iterable[Payment]) -> Decimal:
    return sum((p.amount for p in payments if p.kind == PaymentKind.REFUND), ZERO)


def of_quotation(db: Session, quotation_id) -> list[Payment]:
    return list(db.scalars(select(Payment).where(Payment.quotation_id == quotation_id).order_by(Payment.paid_at, Payment.created_at)))


def paid_by_quotation(db: Session, *where) -> dict:
    """{quotation_id: pagado} para las pantallas que listan muchas (A01, A04)."""
    return dict(db.execute(select(Payment.quotation_id, func.sum(Payment.amount)).where(RECEIVED, *where).group_by(Payment.quotation_id)).all())
