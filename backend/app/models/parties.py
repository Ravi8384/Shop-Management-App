from decimal import Decimal
from sqlalchemy import Boolean, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.catalog import MONEY


class Supplier(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "suppliers"

    name: Mapped[str] = mapped_column(String(200), index=True)
    contact_person: Mapped[str] = mapped_column(String(120), default="")
    phone: Mapped[str] = mapped_column(String(30), default="")
    email: Mapped[str] = mapped_column(String(255), default="")
    address: Mapped[str] = mapped_column(Text, default="")
    gstin: Mapped[str] = mapped_column(String(15), default="")
    opening_balance: Mapped[Decimal] = mapped_column(MONEY, default=0)
    # Opening balance still owed. Starts equal to opening_balance and falls as payments are made.
    opening_due: Mapped[Decimal] = mapped_column(MONEY, default=0)
    payment_terms: Mapped[str] = mapped_column(String(120), default="")
    # Days allowed to pay a bill after its bill date. Each new purchase gets its due date from this.
    credit_days: Mapped[int] = mapped_column(Integer, default=30, server_default="30")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Customer(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "customers"

    name: Mapped[str] = mapped_column(String(200), index=True)
    customer_type: Mapped[str] = mapped_column(String(20), default="retail")
    mobile: Mapped[str] = mapped_column(String(30), default="", index=True)
    email: Mapped[str] = mapped_column(String(255), default="")
    address: Mapped[str] = mapped_column(Text, default="")
    gstin: Mapped[str] = mapped_column(String(15), default="")
    credit_limit: Mapped[Decimal] = mapped_column(MONEY, default=0)
    opening_balance: Mapped[Decimal] = mapped_column(MONEY, default=0)
    opening_due: Mapped[Decimal] = mapped_column(MONEY, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
