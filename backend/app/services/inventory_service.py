"""The only place where stock changes. Every change is locked, checked and recorded as a movement."""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, NotFoundError
from app.models.catalog import Product, ProductVariant, StockMovement
from app.services.common import audit, dec, paginate, utcnow

MOVEMENT_TYPES = {
    "opening_stock", "purchase", "sale", "sales_return", "purchase_return",
    "manual_adjustment", "damaged_stock", "supplier_warranty_out", "supplier_warranty_in",
}


@dataclass(frozen=True)
class StockChange:
    variant_id: UUID
    movement_type: str
    quantity: Decimal            # signed: positive adds stock, negative removes it
    reference_type: str | None = None
    reference_id: UUID | None = None
    reason: str = ""


def stock_status(total: Decimal, min_stock: Decimal) -> str:
    """out_of_stock at zero, low_stock at or below the minimum, otherwise in_stock."""
    total, min_stock = dec(total), dec(min_stock)
    if total <= 0:
        return "out_of_stock"
    if total <= min_stock:
        return "low_stock"
    return "in_stock"


def apply_stock_changes(db: Session, changes: list[StockChange], user_id: UUID | None,
                        when: datetime | None = None) -> None:
    """Apply a batch of stock changes atomically inside the caller's transaction.

    - Variants are locked in id order, so two transactions can never deadlock on each other.
    - A change that would make stock negative is rejected (negative stock is disabled).
    - A document line can only be recorded once for a given movement type (checked here and by
      a unique index), which prevents duplicate stock updates when a request is repeated.
    """
    if not changes:
        return
    for change in changes:
        if change.movement_type not in MOVEMENT_TYPES:
            raise ValueError(f"Unknown movement type {change.movement_type}")

    variant_ids = sorted({c.variant_id for c in changes}, key=str)
    variants = {
        v.id: v
        for v in db.execute(
            select(ProductVariant).where(ProductVariant.id.in_(variant_ids))
            .order_by(ProductVariant.id).with_for_update()
        ).scalars()
    }
    if len(variants) != len(variant_ids):
        raise NotFoundError("Product variant")

    for change in changes:
        if change.reference_id is None:
            continue
        already = db.execute(
            select(StockMovement.id).where(
                StockMovement.reference_type == change.reference_type,
                StockMovement.reference_id == change.reference_id,
                StockMovement.variant_id == change.variant_id,
                StockMovement.movement_type == change.movement_type,
            ).limit(1)
        ).first()
        if already is not None:
            raise AppError("This stock change was already recorded.", 409)

    running = {vid: dec(v.current_stock) for vid, v in variants.items()}
    when = when or utcnow()
    for change in changes:
        variant = variants[change.variant_id]
        new_balance = running[change.variant_id] + change.quantity
        if new_balance < 0:
            available = running[change.variant_id]
            raise AppError(
                f"Not enough stock for {variant.sku}. Available: {available}, needed: {-change.quantity}."
            )
        running[change.variant_id] = new_balance
        db.add(StockMovement(
            variant_id=change.variant_id,
            movement_type=change.movement_type,
            quantity=change.quantity,
            balance_after=new_balance,
            reference_type=change.reference_type,
            reference_id=change.reference_id,
            reason=change.reason,
            movement_date=when,
            created_by_id=user_id,
            created_at=utcnow(),
        ))
    for vid, balance in running.items():
        variants[vid].current_stock = balance
    db.flush()


def create_adjustment(db: Session, data, user_id: UUID | None) -> None:
    """Manual increase, manual decrease, or damaged stock (written off)."""
    if data.adjustment_type == "increase":
        change = StockChange(data.variant_id, "manual_adjustment", dec(data.quantity), reason=data.reason)
    elif data.adjustment_type == "decrease":
        change = StockChange(data.variant_id, "manual_adjustment", -dec(data.quantity), reason=data.reason)
    else:
        change = StockChange(data.variant_id, "damaged_stock", -dec(data.quantity), reason=data.reason)
    apply_stock_changes(db, [change], user_id, data.movement_date)
    audit(db, user_id, "stock_adjustment", "product_variant", data.variant_id,
          {"type": data.adjustment_type, "quantity": str(data.quantity), "reason": data.reason})
    db.commit()


def list_movements(db: Session, variant_id: UUID | None, movement_type: str | None,
                   date_from=None, date_to=None, page: int = 1, page_size: int = 25):
    stmt = (
        select(StockMovement, ProductVariant.sku, Product.name)
        .join(ProductVariant, ProductVariant.id == StockMovement.variant_id)
        .join(Product, Product.id == ProductVariant.product_id)
        .order_by(StockMovement.movement_date.desc(), StockMovement.created_at.desc())
    )
    if variant_id:
        stmt = stmt.where(StockMovement.variant_id == variant_id)
    if movement_type:
        stmt = stmt.where(StockMovement.movement_type == movement_type)
    if date_from:
        stmt = stmt.where(StockMovement.movement_date >= date_from)
    if date_to:
        stmt = stmt.where(StockMovement.movement_date <= date_to)
    return paginate(db, stmt, page, page_size)
