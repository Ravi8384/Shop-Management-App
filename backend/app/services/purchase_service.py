from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError, NotFoundError
from app.db.sequences import PURCHASE_RETURN_SEQ, PURCHASE_SEQ, next_number
from app.models.catalog import Product, ProductVariant
from app.models.finance import PaymentAllocation, Payment
from app.models.parties import Supplier
from app.models.purchasing import Purchase, PurchaseItem, PurchaseReturn, PurchaseReturnItem
from app.schemas.operations import PurchaseIn, PurchaseReturnIn
from app.services.common import audit, dec, get_or_404, get_settings, paginate, utcnow
from app.services.inventory_service import StockChange, apply_stock_changes
from app.utils.dates import bill_state, due_date_for
from app.utils.money import line_amounts, outstanding, payment_status, proportional


def create_purchase(db: Session, data: PurchaseIn, user_id: UUID | None) -> Purchase:
    """Creates a DRAFT. No stock moves and no supplier balance changes until it is received."""
    if data.client_request_id is not None:
        existing = db.execute(select(Purchase).where(Purchase.client_request_id == data.client_request_id)).scalar_one_or_none()
        if existing is not None:
            return existing

    supplier = get_or_404(db, Supplier, data.supplier_id, "Supplier")
    if not supplier.is_active:
        raise AppError("This supplier is inactive.")

    ids = [i.variant_id for i in data.items]
    if len(set(ids)) != len(ids):
        raise AppError("Each product can appear only once on a purchase. Change the quantity instead.",
                       400, {"items": "Duplicate product."})
    variants = {v.id: v for v in db.execute(select(ProductVariant).where(ProductVariant.id.in_(ids))).scalars()}

    priced = []
    for item in data.items:
        variant = variants.get(item.variant_id)
        if variant is None:
            raise NotFoundError("Product variant")
        product = variant.product
        if not product.is_active or not variant.is_active:
            raise AppError(f"{variant.sku} is inactive and cannot be purchased.")
        gst = item.gst_percent if item.gst_percent is not None else product.gst_percent
        try:
            la = line_amounts(dec(item.quantity), dec(item.unit_price), dec(item.discount_amount), dec(gst), "exclusive")
        except ValueError as exc:
            raise AppError(str(exc)) from exc
        priced.append((item, variant, gst, la))

    due = data.due_date or due_date_for(data.purchase_date, supplier.credit_days)
    if due < data.purchase_date:
        raise AppError("The due date cannot be before the bill date.", 400, {"due_date": "Before the bill date."})

    prefix = get_settings(db)["purchase_prefix"]
    purchase = Purchase(
        purchase_number=next_number(db, PURCHASE_SEQ, prefix),
        supplier_id=supplier.id, purchase_date=data.purchase_date, due_date=due,
        supplier_invoice_no=data.supplier_invoice_no, status="draft",
        discount_total=sum((dec(i.discount_amount) for i, *_ in priced), Decimal("0")),
        taxable_total=sum((la.taxable for *_, la in priced), Decimal("0")),
        gst_total=sum((la.gst for *_, la in priced), Decimal("0")),
        total_amount=sum((la.total for *_, la in priced), Decimal("0")),
        paid_amount=Decimal("0"), outstanding_amount=Decimal("0"), payment_status="unpaid",
        notes=data.notes, client_request_id=data.client_request_id, created_by_id=user_id,
    )
    db.add(purchase)
    db.flush()
    for item, variant, gst, la in priced:
        db.add(PurchaseItem(
            purchase_id=purchase.id, variant_id=variant.id, quantity=item.quantity,
            unit_price=item.unit_price, discount_amount=item.discount_amount, gst_percent=gst,
            taxable_amount=la.taxable, gst_amount=la.gst, line_total=la.total,
        ))
    audit(db, user_id, "create", "purchase", purchase.id, {"number": purchase.purchase_number})
    db.commit()
    return purchase


def receive_purchase(db: Session, purchase_id: UUID, user_id: UUID | None) -> Purchase:
    """Stock goes up and the supplier balance is created, exactly once."""
    purchase = db.execute(select(Purchase).where(Purchase.id == purchase_id).with_for_update()).scalar_one_or_none()
    if purchase is None:
        raise NotFoundError("Purchase")
    if purchase.status == "received":
        raise AppError("This purchase has already been received.", 409)
    if purchase.status != "draft":
        raise AppError("Only a draft purchase can be received.")

    items = db.execute(select(PurchaseItem).where(PurchaseItem.purchase_id == purchase.id)).scalars().all()
    apply_stock_changes(db, [
        StockChange(i.variant_id, "purchase", dec(i.quantity), "purchase", purchase.id) for i in items
    ], user_id, utcnow())
    for i in items:
        variant = db.get(ProductVariant, i.variant_id)
        variant.purchase_price = i.unit_price  # latest cost, before GST

    total = dec(purchase.total_amount)
    purchase.status = "received"
    purchase.received_at = utcnow()
    purchase.outstanding_amount = outstanding(total, purchase.paid_amount)
    purchase.payment_status = payment_status(total, purchase.paid_amount)
    audit(db, user_id, "receive", "purchase", purchase.id, {"number": purchase.purchase_number})
    db.commit()
    return purchase


def cancel_draft_purchase(db: Session, purchase_id: UUID, user_id: UUID | None) -> Purchase:
    purchase = get_or_404(db, Purchase, purchase_id, "Purchase")
    if purchase.status != "draft":
        raise AppError("Only a draft purchase can be cancelled. Received stock must be returned instead.")
    purchase.status = "cancelled"
    audit(db, user_id, "cancel", "purchase", purchase.id, {"number": purchase.purchase_number})
    db.commit()
    return purchase


def purchase_return(db: Session, purchase_id: UUID, data: PurchaseReturnIn, user_id: UUID | None) -> PurchaseReturn:
    """Sends received goods back. Stock goes down and the amount owed to the supplier goes down.
    If the return is larger than what is still owed, the difference becomes supplier credit."""
    purchase = db.execute(select(Purchase).where(Purchase.id == purchase_id).with_for_update()).scalar_one_or_none()
    if purchase is None:
        raise NotFoundError("Purchase")
    if purchase.status != "received":
        raise AppError("Returns can only be made against a received purchase.")

    items = {i.id: i for i in db.execute(select(PurchaseItem).where(PurchaseItem.purchase_id == purchase.id)).scalars()}
    plan = []
    for line in data.items:
        item = items.get(line.purchase_item_id)
        if item is None:
            raise AppError("One of the items does not belong to this purchase.")
        left = dec(item.quantity) - dec(item.returned_quantity)
        if dec(line.quantity) > left:
            raise AppError(f"Only {left} can still be returned for this item.", 400, {"items": "Quantity too high."})
        amount = proportional(dec(line.quantity), dec(item.quantity), dec(item.line_total))
        taxable = proportional(dec(line.quantity), dec(item.quantity), dec(item.taxable_amount))
        gst = proportional(dec(line.quantity), dec(item.quantity), dec(item.gst_amount))
        plan.append((line, item, amount, taxable, gst))

    total_return = sum((p[2] for p in plan), Decimal("0"))
    ret = PurchaseReturn(
        return_number=next_number(db, PURCHASE_RETURN_SEQ, "PR"), purchase_id=purchase.id,
        return_date=data.return_date, reason=data.reason, total_amount=total_return, created_by_id=user_id,
    )
    db.add(ret)
    db.flush()
    changes = []
    for line, item, amount, taxable, gst in plan:
        db.add(PurchaseReturnItem(return_id=ret.id, purchase_item_id=item.id, variant_id=item.variant_id,
                                  quantity=line.quantity, amount=amount))
        item.returned_quantity = dec(item.returned_quantity) + dec(line.quantity)
        changes.append(StockChange(item.variant_id, "purchase_return", -dec(line.quantity),
                                   "purchase_return", ret.id, reason=data.reason))
    apply_stock_changes(db, changes, user_id, utcnow())

    purchase.total_amount = dec(purchase.total_amount) - total_return
    purchase.taxable_total = dec(purchase.taxable_total) - sum((p[3] for p in plan), Decimal("0"))
    purchase.gst_total = dec(purchase.gst_total) - sum((p[4] for p in plan), Decimal("0"))
    purchase.outstanding_amount = outstanding(purchase.total_amount, purchase.paid_amount)
    purchase.payment_status = payment_status(purchase.total_amount, purchase.paid_amount)
    audit(db, user_id, "return", "purchase", purchase.id, {"return": ret.return_number, "amount": str(total_return)})
    db.commit()
    return ret


def list_purchases(db: Session, *, q=None, supplier_id=None, status=None, payment=None, due=None,
                   date_from: date | None = None, date_to: date | None = None, page=1, page_size=25):
    stmt = (select(Purchase, Supplier.name)
            .join(Supplier, Supplier.id == Purchase.supplier_id)
            .order_by(Purchase.purchase_date.desc(), Purchase.purchase_number.desc()))
    if q:
        like = f"%{q}%"
        stmt = stmt.where((Purchase.purchase_number.ilike(like)) | (Purchase.supplier_invoice_no.ilike(like))
                          | (Supplier.name.ilike(like)))
    if supplier_id:
        stmt = stmt.where(Purchase.supplier_id == supplier_id)
    if status:
        stmt = stmt.where(Purchase.status == status)
    if payment:
        stmt = stmt.where(Purchase.payment_status == payment)
    if due == "open":
        stmt = stmt.where(Purchase.status == "received", Purchase.outstanding_amount > 0)
    elif due == "overdue":
        stmt = stmt.where(Purchase.status == "received", Purchase.outstanding_amount > 0,
                          Purchase.due_date < date.today())
    if date_from:
        stmt = stmt.where(Purchase.purchase_date >= date_from)
    if date_to:
        stmt = stmt.where(Purchase.purchase_date <= date_to)
    return paginate(db, stmt, page, page_size)


def supplier_bills(db: Session, supplier_id: UUID, page=1, page_size=100) -> dict:
    """Every bill from this supplier (drafts excluded), newest first, with totals over all bills."""
    get_or_404(db, Supplier, supplier_id, "Supplier")
    today = date.today()
    base = select(Purchase).where(Purchase.supplier_id == supplier_id, Purchase.status != "draft")
    rows, total = paginate(db, base.order_by(Purchase.purchase_date.desc(), Purchase.purchase_number.desc()),
                           page, page_size)
    received = Purchase.status == "received"
    totals = db.execute(select(
        func.coalesce(func.sum(Purchase.total_amount).filter(received), 0),
        func.coalesce(func.sum(Purchase.paid_amount).filter(received), 0),
        func.coalesce(func.sum(Purchase.outstanding_amount).filter(received), 0),
        func.coalesce(func.sum(Purchase.outstanding_amount).filter(
            received, Purchase.outstanding_amount > 0, Purchase.due_date < today), 0),
    ).where(Purchase.supplier_id == supplier_id)).one()
    items = []
    for (p,) in rows:
        st = bill_state(p.due_date, dec(p.outstanding_amount), today)
        items.append({
            "id": p.id, "purchase_number": p.purchase_number, "supplier_invoice_no": p.supplier_invoice_no,
            "purchase_date": p.purchase_date, "due_date": p.due_date, "status": p.status,
            "total_amount": dec(p.total_amount), "paid_amount": dec(p.paid_amount),
            "outstanding_amount": dec(p.outstanding_amount), "payment_status": p.payment_status,
            "bill_state": st.state, "days": st.days,
        })
    return {
        "items": items, "total": total, "page": page, "page_size": page_size, "today": today,
        "summary": {"billed": dec(totals[0]), "paid": dec(totals[1]), "balance": dec(totals[2]),
                    "overdue": dec(totals[3])},
    }


def purchase_detail(db: Session, purchase_id: UUID) -> dict:
    purchase = get_or_404(db, Purchase, purchase_id, "Purchase")
    supplier = db.get(Supplier, purchase.supplier_id)
    lines = db.execute(
        select(PurchaseItem, ProductVariant.sku, Product.name)
        .join(ProductVariant, ProductVariant.id == PurchaseItem.variant_id)
        .join(Product, Product.id == ProductVariant.product_id)
        .where(PurchaseItem.purchase_id == purchase.id)
    ).all()
    payments = db.execute(
        select(Payment, PaymentAllocation.amount)
        .join(PaymentAllocation, PaymentAllocation.payment_id == Payment.id)
        .where(PaymentAllocation.purchase_id == purchase.id)
        .order_by(Payment.payment_date)
    ).all()
    returns = db.execute(
        select(PurchaseReturn).where(PurchaseReturn.purchase_id == purchase.id).order_by(PurchaseReturn.return_date)
    ).scalars().all()
    return {"purchase": purchase, "supplier": supplier, "lines": lines, "payments": payments, "returns": returns}
