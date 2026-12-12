"""Shared SQLAlchemy types for the btis schema."""

from decimal import Decimal

from sqlalchemy import CheckConstraint, MetaData, Numeric
from sqlalchemy.orm import DeclarativeBase

RAO = Numeric(78, 0)
USD = Numeric(38, 18)
RATIO = Numeric(38, 18)
# Display scale for price_rao / RAO_PER_TAO. The integer rao column stays authoritative.
RAO_PER_TAO = 1_000_000_000

NAMING = {
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(schema="btis", naming_convention=NAMING)


def whole_rao(value: object) -> int | None:
    """Read unsigned rao without rounding. PostgreSQL NUMERIC can also hold NaN."""
    if type(value) is int:
        return value if value >= 0 else None
    if not isinstance(value, Decimal) or not value.is_finite() or value < 0 or value != value.to_integral_value():
        return None
    return int(value)


def nonnegative(column: str) -> CheckConstraint:
    """Unsigned chain amounts stay NULL or >= 0. Zero is observed; NULL is not."""
    return CheckConstraint(
        f"{column} IS NULL OR {column} >= 0",
        name=f"{column}_nonneg",
    )
