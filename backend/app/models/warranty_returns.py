"""Warranty items sent to a supplier and the receipts when the supplier sends them back.

Items left with a supplier are out of our stock until they come back. No money moves here:
the supplier's balance is only changed by bills and payments."""
import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import Date, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.catalog import QTY


class SupplierWarrantyReturn(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "supplier_warranty_returns"

    return_number: Mapped[str] = mapped_column(String(30), unique=True)
    supplier_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("suppliers.id"), index=True)
    variant_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("product_variants.id"), index=True)
    quantity: Mapped[Decimal] = mapped_column(QTY)                       # sent to the supplier
    received_quantity: Mapped[Decimal] = mapped_column(QTY, default=0)   # already back with us
    sent_date: Mapped[date] = mapped_column(Date, index=True)
    status: Mapped[str] = mapped_column(String(20), default="with_supplier", index=True)  # with_supplier|partly_received|received
    reason: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"), nullable=True)


class SupplierWarrantyReceipt(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "supplier_warranty_receipts"

    return_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("supplier_warranty_returns.id"), index=True)
    quantity: Mapped[Decimal] = mapped_column(QTY)
    received_date: Mapped[date] = mapped_column(Date)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"), nullable=True)
