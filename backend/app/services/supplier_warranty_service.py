"""Warranty items left with a supplier. Sending them takes them out of stock; each receipt
brings back the quantity received. Quantities cannot go past what is still with the supplier."""
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, NotFoundError
from app.db.sequences import SUPPLIER_WARRANTY_SEQ, next_number
from app.models.catalog import Product, ProductVariant
from app.models.parties import Supplier
from app.models.warranty_returns import SupplierWarrantyReceipt, SupplierWarrantyReturn
from app.schemas.operations import SupplierWarrantyReceiveIn, SupplierWarrantySendIn
from app.services.common import audit, dec, get_or_404, utcnow
from app.services.inventory_service import StockChange, apply_stock_changes


def _status(quantity: Decimal, received: Decimal) -> str:
    if received <= 0:
        return "with_supplier"
    if received >= quantity:
        return "received"
    return "partly_received"


def list_returns(db: Session, supplier_id: UUID) -> list[dict]:
    get_or_404(db, Supplier, supplier_id, "Supplier")
    rows = db.execute(
        select(SupplierWarrantyReturn, ProductVariant.sku, Product.name)
        .join(ProductVariant, ProductVariant.id == SupplierWarrantyReturn.variant_id)
        .join(Product, Product.id == ProductVariant.product_id)
        .where(SupplierWarrantyReturn.supplier_id == supplier_id)
        .order_by(SupplierWarrantyReturn.sent_date.desc(), SupplierWarrantyReturn.return_number.desc())
    ).all()
    ids = [r.id for r, *_ in rows]
    receipts_by_return: dict[UUID, list[dict]] = {i: [] for i in ids}
    if ids:
        receipts = db.execute(
            select(SupplierWarrantyReceipt).where(SupplierWarrantyReceipt.return_id.in_(ids))
            .order_by(SupplierWarrantyReceipt.received_date)
        ).scalars().all()
        for rc in receipts:
            receipts_by_return[rc.return_id].append({
                "id": rc.id, "quantity": dec(rc.quantity), "received_date": rc.received_date, "notes": rc.notes,
            })

    items = []
    for ret, sku, product_name in rows:
        qty, got = dec(ret.quantity), dec(ret.received_quantity)
        items.append({
            "id": ret.id, "return_number": ret.return_number, "variant_id": ret.variant_id,
            "sku": sku, "product_name": product_name,
            "quantity": qty, "received_quantity": got, "still_with_supplier": qty - got,
            "sent_date": ret.sent_date, "status": ret.status, "reason": ret.reason, "notes": ret.notes,
            "receipts": receipts_by_return.get(ret.id, []),
        })
    return items


def send_to_supplier(db: Session, supplier_id: UUID, data: SupplierWarrantySendIn, user_id: UUID | None) -> SupplierWarrantyReturn:
    supplier = get_or_404(db, Supplier, supplier_id, "Supplier")
    if not supplier.is_active:
        raise AppError("This supplier is inactive.")
    variant = get_or_404(db, ProductVariant, data.variant_id, "Product variant")

    quantity = dec(data.quantity)
    ret = SupplierWarrantyReturn(
        return_number=next_number(db, SUPPLIER_WARRANTY_SEQ, "SWR"),
        supplier_id=supplier.id, variant_id=variant.id, quantity=quantity, received_quantity=Decimal("0"),
        sent_date=data.sent_date, status="with_supplier", reason=data.reason, notes=data.notes,
        created_by_id=user_id,
    )
    db.add(ret)
    db.flush()
    # Stock goes down now; the item is not ours again until it is received back.
    apply_stock_changes(db, [
        StockChange(variant.id, "supplier_warranty_out", -quantity, "supplier_warranty_return", ret.id,
                    reason=f"Sent to {supplier.name}"),
    ], user_id, utcnow())
    audit(db, user_id, "send", "supplier_warranty_return", ret.id,
          {"number": ret.return_number, "sku": variant.sku, "quantity": str(quantity), "supplier": supplier.name})
    db.commit()
    return ret


def receive_from_supplier(db: Session, supplier_id: UUID, return_id: UUID, data: SupplierWarrantyReceiveIn,
                          user_id: UUID | None) -> SupplierWarrantyReturn:
    ret = db.execute(
        select(SupplierWarrantyReturn).where(SupplierWarrantyReturn.id == return_id).with_for_update()
    ).scalar_one_or_none()
    if ret is None or ret.supplier_id != supplier_id:
        raise NotFoundError("Warranty return")

    quantity = dec(data.quantity)
    quantity_total, already = dec(ret.quantity), dec(ret.received_quantity)
    left = quantity_total - already
    if left <= 0:
        raise AppError("All of these items have already been received back.", 409)
    if quantity > left:
        raise AppError(f"Only {left} is still with the supplier.", 400, {"quantity": "More than is still with the supplier."})

    receipt = SupplierWarrantyReceipt(
        return_id=ret.id, quantity=quantity, received_date=data.received_date,
        notes=data.notes, created_by_id=user_id,
    )
    db.add(receipt)
    db.flush()
    apply_stock_changes(db, [
        StockChange(ret.variant_id, "supplier_warranty_in", quantity, "supplier_warranty_receipt", receipt.id,
                    reason=f"Received back from supplier on {ret.return_number}"),
    ], user_id, utcnow())

    ret.received_quantity = already + quantity
    ret.status = _status(quantity_total, dec(ret.received_quantity))
    audit(db, user_id, "receive", "supplier_warranty_return", ret.id,
          {"number": ret.return_number, "quantity": str(quantity), "status": ret.status})
    db.commit()
    return ret
