"""Billing counter: create invoices, cancel them, and process returns. All in one transaction each."""
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, NotFoundError
from app.db.sequences import INVOICE_SEQ, PAYMENT_SEQ, SALES_RETURN_SEQ, WARRANTY_SEQ, next_number
from app.models.catalog import Product, ProductVariant
from app.models.after_sales import Warranty
from app.models.finance import Payment, PaymentAllocation
from app.models.parties import Customer
from app.models.selling import Sale, SaleItem, SalesReturn, SalesReturnItem
from app.schemas.operations import SaleIn, SalesReturnIn
from app.services.common import add_months, audit, dec, get_or_404, get_settings, paginate, utcnow
from app.services.inventory_service import StockChange, apply_stock_changes
from app.services.parties_service import customer_outstanding_map
from app.utils.money import line_amounts, outstanding, payment_status, proportional, r2


def create_sale(db: Session, data: SaleIn, user_id: UUID | None) -> Sale:
    if data.client_request_id is not None:
        existing = db.execute(select(Sale).where(Sale.client_request_id == data.client_request_id)).scalar_one_or_none()
        if existing is not None:
            return existing

    customer = None
    if data.customer_id is not None:
        customer = get_or_404(db, Customer, data.customer_id, "Customer")
        if not customer.is_active:
            raise AppError("This customer is inactive.")

    ids = [i.variant_id for i in data.items]
    if len(set(ids)) != len(ids):
        raise AppError("Each product can appear only once on an invoice. Change the quantity instead.",
                       400, {"items": "Duplicate product."})
    variants = {
        v.id: v for v in db.execute(
            select(ProductVariant).where(ProductVariant.id.in_(ids))
            .order_by(ProductVariant.id).with_for_update()
        ).scalars()
    }

    priced = []
    for item in data.items:
        variant = variants.get(item.variant_id)
        if variant is None:
            raise NotFoundError("Product variant")
        product = variant.product
        if not variant.is_active or not product.is_active:
            raise AppError(f"{variant.sku} is inactive and cannot be sold.")
        price = item.unit_price if item.unit_price is not None else variant.selling_price
        if product.warranty_months > 0 and dec(item.quantity) % 1 != 0:
            raise AppError(f"{variant.sku} has a warranty, so it must be sold in whole units.",
                           400, {"items": "Warranty items need a whole quantity."})
        try:
            la = line_amounts(dec(item.quantity), dec(price), dec(item.discount_amount),
                              dec(product.gst_percent), data.pricing_mode)
        except ValueError as exc:
            raise AppError(str(exc)) from exc
        priced.append((item, variant, product, price, la))

    grand = sum((la.total for *_, la in priced), Decimal("0"))
    paid = dec(data.amount_paid)
    if paid > grand:
        raise AppError("Amount paid is more than the invoice total.", 400, {"amount_paid": "Too high."})
    if customer is None and paid < grand:
        raise AppError("Walk-in sales must be paid in full. Choose a customer to sell on credit.",
                       400, {"amount_paid": "Walk-in sales must be paid in full."})
    due = grand - paid

    settings = get_settings(db)
    now = utcnow()
    sale = Sale(
        invoice_number=next_number(db, INVOICE_SEQ, settings["invoice_prefix"]),
        sale_date=now, customer_id=customer.id if customer else None,
        pricing_mode=data.pricing_mode, status="confirmed", payment_method=data.payment_method if paid > 0 else "credit",
        discount_total=sum((dec(i.discount_amount) for i, *_ in priced), Decimal("0")),
        taxable_total=sum((la.taxable for *_, la in priced), Decimal("0")),
        gst_total=sum((la.gst for *_, la in priced), Decimal("0")),
        grand_total=grand, paid_amount=paid, outstanding_amount=outstanding(grand, paid),
        payment_status=payment_status(grand, paid), notes=data.notes,
        client_request_id=data.client_request_id, created_by_id=user_id,
    )
    db.add(sale)
    db.flush()

    sale_lines = []
    for item, variant, product, price, la in priced:
        line = SaleItem(
            sale_id=sale.id, variant_id=variant.id, quantity=item.quantity, returned_quantity=0,
            unit_price=price, unit_cost=variant.purchase_price, discount_amount=item.discount_amount,
            gst_percent=product.gst_percent, taxable_amount=la.taxable, gst_amount=la.gst, line_total=la.total,
        )
        db.add(line)
        sale_lines.append((line, variant, product, item))
    db.flush()

    # One warranty per whole unit sold, starting on the invoice date.
    purchase_date = now.date()
    for line, variant, product, item in sale_lines:
        if product.warranty_months <= 0:
            continue
        for _ in range(int(dec(item.quantity))):
            db.add(Warranty(
                warranty_number=next_number(db, WARRANTY_SEQ, "WR"),
                variant_id=variant.id, customer_id=customer.id if customer else None, sale_id=sale.id,
                sale_item_id=line.id, purchase_date=purchase_date, duration_months=product.warranty_months,
                expiry_date=add_months(purchase_date, product.warranty_months), serial_number="",
                status="registered",
            ))
    apply_stock_changes(db, [
        StockChange(variant.id, "sale", -dec(item.quantity), "sale", sale.id)
        for item, variant, *_ in priced
    ], user_id, now)

    if paid > 0 and customer is not None:
        payment = Payment(
            payment_number=next_number(db, PAYMENT_SEQ, "PMT"), party_type="customer",
            customer_id=customer.id, amount=paid, unallocated_amount=Decimal("0"),
            payment_date=now.date(), method=data.payment_method if data.payment_method != "credit" else "cash",
            reference_number=data.reference_number, notes=f"Paid with invoice {sale.invoice_number}",
            created_by_id=user_id,
        )
        db.add(payment)
        db.flush()
        db.add(PaymentAllocation(payment_id=payment.id, sale_id=sale.id, amount=paid))

    audit(db, user_id, "create", "sale", sale.id, {"invoice": sale.invoice_number, "total": str(grand)})
    db.commit()
    return sale


def cancel_sale(db: Session, sale_id: UUID, reason: str, user_id: UUID | None) -> Sale:
    sale = db.execute(select(Sale).where(Sale.id == sale_id).with_for_update()).scalar_one_or_none()
    if sale is None:
        raise NotFoundError("Invoice")
    if sale.status != "confirmed":
        raise AppError("This invoice is already cancelled.")
    if dec(sale.paid_amount) > 0:
        raise AppError("This invoice has payments. Refund them with a sales return before cancelling.")

    items = db.execute(select(SaleItem).where(SaleItem.sale_id == sale.id)).scalars().all()
    changes = []
    for item in items:
        restock = dec(item.quantity) - dec(item.returned_quantity)  # already-returned goods are back on the shelf
        if restock > 0:
            changes.append(StockChange(item.variant_id, "sales_return", restock, "sale_cancel", sale.id, reason))
    apply_stock_changes(db, changes, user_id, utcnow())

    sale.status = "cancelled"
    sale.cancelled_at = utcnow()
    sale.cancel_reason = reason
    sale.outstanding_amount = Decimal("0")
    sale.payment_status = "unpaid"
    # A cancelled invoice carries no warranty.
    for warranty in db.execute(select(Warranty).where(Warranty.sale_id == sale.id, Warranty.status != "closed")).scalars():
        warranty.status = "closed"
    audit(db, user_id, "cancel", "sale", sale.id, {"invoice": sale.invoice_number, "reason": reason})
    db.commit()
    return sale


def sales_return(db: Session, sale_id: UUID, data: SalesReturnIn, user_id: UUID | None) -> SalesReturn:
    sale = db.execute(select(Sale).where(Sale.id == sale_id).with_for_update()).scalar_one_or_none()
    if sale is None:
        raise NotFoundError("Invoice")
    if sale.status != "confirmed":
        raise AppError("Cannot return items from a cancelled invoice.")
    if sale.customer_id is None and data.refund_mode == "credit":
        raise AppError("Walk-in customers are refunded in cash. Choose refund mode 'refund'.")

    lines = {i.id: i for i in db.execute(select(SaleItem).where(SaleItem.sale_id == sale.id)).scalars()}
    plan = []
    for line in data.items:
        item = lines.get(line.sale_item_id)
        if item is None:
            raise AppError("One of the items does not belong to this invoice.")
        left = dec(item.quantity) - dec(item.returned_quantity)
        if dec(line.quantity) > left:
            raise AppError(f"Only {left} can still be returned for this item.", 400, {"items": "Quantity too high."})
        amount = proportional(dec(line.quantity), dec(item.quantity), dec(item.line_total))
        taxable = proportional(dec(line.quantity), dec(item.quantity), dec(item.taxable_amount))
        gst = proportional(dec(line.quantity), dec(item.quantity), dec(item.gst_amount))
        plan.append((line, item, amount, taxable, gst))

    refund_total = sum((p[2] for p in plan), Decimal("0"))
    if data.refund_mode == "refund" and refund_total > dec(sale.paid_amount):
        raise AppError("The refund is more than the amount paid on this invoice. Use credit instead.",
                       400, {"refund_mode": "More than the amount paid."})

    ret = SalesReturn(
        return_number=next_number(db, SALES_RETURN_SEQ, "SR"), sale_id=sale.id,
        return_date=data.return_date or utcnow(), reason=data.reason, refund_mode=data.refund_mode,
        refund_amount=refund_total, created_by_id=user_id,
    )
    db.add(ret)
    db.flush()
    changes = []
    for line, item, amount, *_ in plan:
        db.add(SalesReturnItem(return_id=ret.id, sale_item_id=item.id, variant_id=item.variant_id,
                               quantity=line.quantity, condition=line.condition, amount=amount))
        item.returned_quantity = dec(item.returned_quantity) + dec(line.quantity)
        # Each whole unit returned closes one of this line's warranties (the most recent ones first).
        units_back = int(dec(line.quantity))
        if units_back > 0:
            open_warranties = db.execute(
                select(Warranty).where(Warranty.sale_item_id == item.id, Warranty.status != "closed")
                .order_by(Warranty.created_at.desc()).limit(units_back)
            ).scalars().all()
            for warranty in open_warranties:
                warranty.status = "closed"
        if line.condition == "saleable":
            changes.append(StockChange(item.variant_id, "sales_return", dec(line.quantity),
                                       "sales_return", ret.id, data.reason))
        else:
            # Damaged goods do not go back on sale. The zero-quantity entry keeps a record of them.
            changes.append(StockChange(item.variant_id, "damaged_stock", Decimal("0"),
                                       "sales_return", ret.id, f"Returned damaged: {line.quantity}. {data.reason}"))
    apply_stock_changes(db, changes, user_id, utcnow())

    sale.grand_total = dec(sale.grand_total) - refund_total
    sale.taxable_total = dec(sale.taxable_total) - sum((p[3] for p in plan), Decimal("0"))
    sale.gst_total = dec(sale.gst_total) - sum((p[4] for p in plan), Decimal("0"))
    if data.refund_mode == "refund":
        sale.paid_amount = dec(sale.paid_amount) - refund_total
    sale.outstanding_amount = outstanding(sale.grand_total, sale.paid_amount)
    sale.payment_status = payment_status(sale.grand_total, sale.paid_amount)
    audit(db, user_id, "return", "sale", sale.id,
          {"return": ret.return_number, "amount": str(refund_total), "mode": data.refund_mode})
    db.commit()
    return ret


def list_sales(db: Session, *, q=None, customer_id=None, customer_type=None, status=None,
               payment=None, date_from: date | None = None, date_to: date | None = None,
               created_by_id: UUID | None = None, sort=None, order=None, page=1, page_size=25):
    stmt = (select(Sale, Customer.name)
            .outerjoin(Customer, Customer.id == Sale.customer_id)
            .order_by(Sale.sale_date.desc()))
    if q:
        like = f"%{q}%"
        stmt = stmt.where((Sale.invoice_number.ilike(like)) | (Customer.name.ilike(like)))
    if customer_id:
        stmt = stmt.where(Sale.customer_id == customer_id)
    if customer_type:
        stmt = stmt.where(Customer.customer_type == customer_type)
    if status:
        stmt = stmt.where(Sale.status == status)
    if payment:
        stmt = stmt.where(Sale.payment_status == payment)
    if created_by_id is not None:
        stmt = stmt.where(Sale.created_by_id == created_by_id)
    if date_from:
        stmt = stmt.where(Sale.sale_date >= datetime.combine(date_from, datetime.min.time(), tzinfo=UTC))
    if date_to:
        stmt = stmt.where(Sale.sale_date <= datetime.combine(date_to, datetime.max.time(), tzinfo=UTC))
    return paginate(db, stmt, page, page_size)


def sale_detail(db: Session, sale_id: UUID) -> dict:
    sale = get_or_404(db, Sale, sale_id, "Invoice")
    customer = db.get(Customer, sale.customer_id) if sale.customer_id else None
    lines = db.execute(
        select(SaleItem, ProductVariant.sku, Product.name)
        .join(ProductVariant, ProductVariant.id == SaleItem.variant_id)
        .join(Product, Product.id == ProductVariant.product_id)
        .where(SaleItem.sale_id == sale.id)
    ).all()
    payments = db.execute(
        select(Payment, PaymentAllocation.amount)
        .join(PaymentAllocation, PaymentAllocation.payment_id == Payment.id)
        .where(PaymentAllocation.sale_id == sale.id).order_by(Payment.payment_date)
    ).all()
    returns = db.execute(
        select(SalesReturn).where(SalesReturn.sale_id == sale.id).order_by(SalesReturn.return_date)
    ).scalars().all()
    return {"sale": sale, "customer": customer, "lines": lines, "payments": payments, "returns": returns}
