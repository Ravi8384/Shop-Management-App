import uuid
from datetime import date

from sqlalchemy import Date, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Warranty(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "warranties"

    warranty_number: Mapped[str] = mapped_column(String(30), unique=True)
    variant_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("product_variants.id"), index=True)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("customers.id"), nullable=True, index=True)
    sale_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("sales.id"), nullable=True, index=True)
    # The invoice line this warranty came from. Used to close warranties when the item is returned.
    sale_item_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("sale_items.id"), nullable=True, index=True)
    purchase_date: Mapped[date] = mapped_column(Date)
    duration_months: Mapped[int] = mapped_column(Integer)
    expiry_date: Mapped[date] = mapped_column(Date, index=True)
    serial_number: Mapped[str] = mapped_column(String(100), default="")
    # registered | under_review | approved | rejected | repaired | replaced | closed
    status: Mapped[str] = mapped_column(String(20), default="registered", index=True)


class WarrantyClaim(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "warranty_claims"

    warranty_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("warranties.id"), index=True)
    claim_date: Mapped[date] = mapped_column(Date)
    issue_description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="under_review")
    resolution_notes: Mapped[str] = mapped_column(Text, default="")
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"), nullable=True)
