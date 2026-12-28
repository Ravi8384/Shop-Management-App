import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.catalog import MONEY, PCT, QTY


class Sale(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """An invoice. customer_id is NULL for walk-in sales."""

    __tablename__ = "sales"

    invoice_number: Mapped[str] = mapped_column(String(30), unique=True)
    sale_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("customers.id"), nullable=True, index=True)
    pricing_mode: Mapped[str] = mapped_column(String(20), default="exclusive")  # exclusive|inclusive
    payment_method: Mapped[str] = mapped_column(String(20), default="cash")  # method of the first payment
    status: Mapped[str] = mapped_column(String(20), default="confirmed", index=True)  # confirmed|cancelled
    discount_total: Mapped[Decimal] = mapped_column(MONEY, default=0)
    taxable_total: Mapped[Decimal] = mapped_column(MONEY, default=0)
    gst_total: Mapped[Decimal] = mapped_column(MONEY, default=0)
    grand_total: Mapped[Decimal] = mapped_column(MONEY, default=0)
    paid_amount: Mapped[Decimal] = mapped_column(MONEY, default=0)
    outstanding_amount: Mapped[Decimal] = mapped_column(MONEY, default=0)  # negative = credit owed to customer
    payment_status: Mapped[str] = mapped_column(String(20), default="unpaid")  # unpaid|partial|paid
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_reason: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    client_request_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, unique=True, nullable=True)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"), nullable=True)

    customer = relationship("Customer")
    items: Mapped[list["SaleItem"]] = relationship(
        back_populates="sale", cascade="all, delete-orphan", order_by="SaleItem.id"
    )


class SaleItem(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "sale_items"

    sale_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("sales.id"), index=True)
    variant_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("product_variants.id"), index=True)
    quantity: Mapped[Decimal] = mapped_column(QTY)
    returned_quantity: Mapped[Decimal] = mapped_column(QTY, default=0)
    unit_price: Mapped[Decimal] = mapped_column(MONEY)   # exclusive or inclusive of GST, per sale pricing_mode
    unit_cost: Mapped[Decimal] = mapped_column(MONEY, default=0)  # purchase price snapshot for gross profit
    discount_amount: Mapped[Decimal] = mapped_column(MONEY, default=0)
    gst_percent: Mapped[Decimal] = mapped_column(PCT)
    taxable_amount: Mapped[Decimal] = mapped_column(MONEY)
    gst_amount: Mapped[Decimal] = mapped_column(MONEY)
    line_total: Mapped[Decimal] = mapped_column(MONEY)

    sale: Mapped[Sale] = relationship(back_populates="items")
    variant = relationship("ProductVariant")


class SalesReturn(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "sales_returns"

    return_number: Mapped[str] = mapped_column(String(30), unique=True)
    sale_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("sales.id"), index=True)
    return_date: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(Text, default="")
    refund_mode: Mapped[str] = mapped_column(String(20))  # refund (cash back) | credit (kept on account)
    refund_amount: Mapped[Decimal] = mapped_column(MONEY)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"), nullable=True)

    items: Mapped[list["SalesReturnItem"]] = relationship(
        back_populates="sales_return", cascade="all, delete-orphan"
    )


class SalesReturnItem(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "sales_return_items"

    return_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("sales_returns.id"), index=True)
    sale_item_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("sale_items.id"), index=True)
    variant_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("product_variants.id"))
    quantity: Mapped[Decimal] = mapped_column(QTY)
    condition: Mapped[str] = mapped_column(String(20))  # saleable | damaged
    amount: Mapped[Decimal] = mapped_column(MONEY)

    sales_return: Mapped[SalesReturn] = relationship(back_populates="items")
