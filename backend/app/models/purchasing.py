import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.catalog import MONEY, PCT, QTY


class Purchase(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "purchases"

    purchase_number: Mapped[str] = mapped_column(String(30), unique=True)
    supplier_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("suppliers.id"), index=True)
    purchase_date: Mapped[date] = mapped_column(Date, index=True)
    supplier_invoice_no: Mapped[str] = mapped_column(String(60), default="")
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)  # draft|received|cancelled
    discount_total: Mapped[Decimal] = mapped_column(MONEY, default=0)
    taxable_total: Mapped[Decimal] = mapped_column(MONEY, default=0)
    gst_total: Mapped[Decimal] = mapped_column(MONEY, default=0)
    total_amount: Mapped[Decimal] = mapped_column(MONEY, default=0)
    paid_amount: Mapped[Decimal] = mapped_column(MONEY, default=0)
    outstanding_amount: Mapped[Decimal] = mapped_column(MONEY, default=0)
    payment_status: Mapped[str] = mapped_column(String(20), default="unpaid")  # unpaid|partial|paid
    received_at: Mapped[datetime | None] = mapped_column(nullable=True)
    # Payment due date for the bill. Overdue when unpaid after this date.
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    client_request_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, unique=True, nullable=True)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"), nullable=True)

    supplier = relationship("Supplier")
    items: Mapped[list["PurchaseItem"]] = relationship(
        back_populates="purchase", cascade="all, delete-orphan", order_by="PurchaseItem.id"
    )


class PurchaseItem(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "purchase_items"

    purchase_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("purchases.id"), index=True)
    variant_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("product_variants.id"), index=True)
    quantity: Mapped[Decimal] = mapped_column(QTY)
    returned_quantity: Mapped[Decimal] = mapped_column(QTY, default=0)
    unit_price: Mapped[Decimal] = mapped_column(MONEY)
    discount_amount: Mapped[Decimal] = mapped_column(MONEY, default=0)
    gst_percent: Mapped[Decimal] = mapped_column(PCT)
    taxable_amount: Mapped[Decimal] = mapped_column(MONEY)
    gst_amount: Mapped[Decimal] = mapped_column(MONEY)
    line_total: Mapped[Decimal] = mapped_column(MONEY)

    purchase: Mapped[Purchase] = relationship(back_populates="items")
    variant = relationship("ProductVariant")


class PurchaseReturn(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "purchase_returns"

    return_number: Mapped[str] = mapped_column(String(30), unique=True)
    purchase_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("purchases.id"), index=True)
    return_date: Mapped[date] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(Text, default="")
    total_amount: Mapped[Decimal] = mapped_column(MONEY)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"), nullable=True)

    items: Mapped[list["PurchaseReturnItem"]] = relationship(
        back_populates="purchase_return", cascade="all, delete-orphan"
    )


class PurchaseReturnItem(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "purchase_return_items"

    return_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("purchase_returns.id"), index=True)
    purchase_item_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("purchase_items.id"), index=True)
    variant_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("product_variants.id"))
    quantity: Mapped[Decimal] = mapped_column(QTY)
    amount: Mapped[Decimal] = mapped_column(MONEY)

    purchase_return: Mapped[PurchaseReturn] = relationship(back_populates="items")
