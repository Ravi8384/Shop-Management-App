from decimal import Decimal
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

MONEY = Numeric(14, 2)
QTY = Numeric(14, 3)
PCT = Numeric(5, 2)


class Category(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "categories"

    name: Mapped[str] = mapped_column(String(120), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Brand(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "brands"

    name: Mapped[str] = mapped_column(String(120), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Product(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "products"

    name: Mapped[str] = mapped_column(String(200), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    category_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("categories.id"), index=True)
    brand_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("brands.id"), nullable=True, index=True)
    unit: Mapped[str] = mapped_column(String(20))
    gst_percent: Mapped[Decimal] = mapped_column(PCT)
    min_stock: Mapped[Decimal] = mapped_column(QTY, default=0)
    # 0 means the product carries no warranty. Each whole unit sold gets its own warranty.
    warranty_months: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    category: Mapped[Category] = relationship()
    brand: Mapped[Brand | None] = relationship()
    variants: Mapped[list["ProductVariant"]] = relationship(
        back_populates="product", cascade="all, delete-orphan", order_by="ProductVariant.sku"
    )


class ProductVariant(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """The sellable, stockable unit. Each variant has its own SKU, prices and stock."""

    __tablename__ = "product_variants"

    product_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("products.id"), index=True)
    sku: Mapped[str] = mapped_column(String(60), unique=True, index=True)
    size: Mapped[str] = mapped_column(String(60), default="")
    color: Mapped[str] = mapped_column(String(60), default="")
    purchase_price: Mapped[Decimal] = mapped_column(MONEY, default=0)
    selling_price: Mapped[Decimal] = mapped_column(MONEY, default=0)
    mrp: Mapped[Decimal] = mapped_column(MONEY, default=0)
    current_stock: Mapped[Decimal] = mapped_column(QTY, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    product: Mapped[Product] = relationship(back_populates="variants")


class StockMovement(Base, UUIDPrimaryKeyMixin):
    """Append-only ledger. current_stock on the variant always equals the last balance_after."""

    __tablename__ = "stock_movements"
    __table_args__ = (
        # One movement per document line: makes a repeated receive/return impossible.
        Index(
            "uq_stock_movement_reference",
            "reference_type", "reference_id", "variant_id", "movement_type",
            unique=True,
            postgresql_where="reference_id IS NOT NULL",
        ),
    )

    variant_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("product_variants.id"), index=True)
    movement_type: Mapped[str] = mapped_column(String(30), index=True)
    quantity: Mapped[Decimal] = mapped_column(QTY)  # signed change
    balance_after: Mapped[Decimal] = mapped_column(QTY)
    reference_type: Mapped[str | None] = mapped_column(String(30), nullable=True)
    reference_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    reason: Mapped[str] = mapped_column(Text, default="")
    movement_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
