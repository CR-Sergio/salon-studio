"""Base declarativa y columnas comunes."""
import uuid

from sqlalchemy import ForeignKey, Numeric
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

Money = Numeric(12, 2)
Percent = Numeric(5, 2)


class Base(DeclarativeBase):
    pass


def pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def fk(target: str, nullable: bool = False) -> Mapped:
    return mapped_column(UUID(as_uuid=True), ForeignKey(target, ondelete="CASCADE" if not nullable else "SET NULL"), nullable=nullable, index=True)


def fk_restrict(target: str) -> Mapped:
    """FK que impide borrar el padre (un recinto con eventos o apartados no se borra)."""
    return mapped_column(UUID(as_uuid=True), ForeignKey(target, ondelete="RESTRICT"), index=True)
