"""Customer and supplier payments. Money received or paid is always allocated to invoices
(oldest first, unless a specific invoice is chosen), then to the opening balance.
Anything above what is owed is refused unless it is explicitly recorded as an advance.

A recorded payment can be corrected. The correction first undoes every allocation the payment made
(restoring the invoices and the opening balance), then allocates the corrected amount again,
all inside one transaction."""
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, NotFoundError
from app.db.sequences import PAYMENT_SEQ, next_number
from app.models.finance import Payment, PaymentAllocation
from app.models.parties import Customer, Supplier
from app.models.purchasing import Purchase
from app.models.selling import Sale
from app.schemas.operations import PaymentIn, PaymentUpdateIn
from app.services.common import audit, dec, get_or_404, paginate
from app.utils.money import outstanding, payment_status, r2


def _apply_to_document(doc, amount: Decimal) -> None:
    """Add a payment (or, with a negative amount, undo one) on a sale or purchase and recompute its status."""
    doc.paid_amount = r2(dec(doc.paid_amount) + amount)
    total = dec(doc.grand_total if hasattr(doc, "grand_total") else doc.total_amount)
    doc.outstanding_amount = outstanding(total, doc.paid_amount)
    doc.payment_status = payment_status(total, doc.paid_amount)


def _open_sales(db: Session, customer_id: UUID):
    return db.execute(
        select(Sale).where(Sale.customer_id == customer_id, Sale.status == "confirmed",
                           Sale.outstanding_amount > 0)
        .order_by(Sale.sale_date).with_for_update()
    ).scalars().all()


def _open_purchases(db: Session, supplier_id: UUID):
    return db.execute(
        select(Purchase).where(Purchase.supplier_id == supplier_id, Purchase.status == "received",
                               Purchase.outstanding_amount > 0)
        .order_by(Purchase.purchase_date).with_for_update()
    ).scalars().all()


def record_payment(db: Session, data: PaymentIn, user_id: UUID | None) -> Payment:
    if data.client_request_id is not None:
        existing = db.execute(select(Payment).where(Payment.client_request_id == data.client_request_id)).scalar_one_or_none()
        if existing is not None:
            return existing

    amount = dec(data.amount)
    if data.party_type == "customer":
        party = get_or_404(db, Customer, data.customer_id, "Customer")
        if not party.is_active:
            raise AppError("This customer is inactive.")
        targets = _customer_targets(db, party, data, amount)
    else:
        party = get_or_404(db, Supplier, data.supplier_id, "Supplier")
        if not party.is_active:
            raise AppError("This supplier is inactive.")
        targets = _supplier_targets(db, party, data, amount)

    payment = Payment(
        payment_number=next_number(db, PAYMENT_SEQ, "PMT"),
        party_type=data.party_type,
        customer_id=data.customer_id if data.party_type == "customer" else None,
        supplier_id=data.supplier_id if data.party_type == "supplier" else None,
        amount=amount, unallocated_amount=Decimal("0"), payment_date=data.payment_date,
        method=data.method, reference_number=data.reference_number, notes=data.notes,
        client_request_id=data.client_request_id, created_by_id=user_id,
    )
    db.add(payment)
    db.flush()

    _allocate(db, payment, party, amount, targets, data.allow_advance)
    audit(db, user_id, "payment", data.party_type, data.customer_id or data.supplier_id,
          {"payment": payment.payment_number, "amount": str(amount), "method": data.method})
    db.commit()
    return payment


def _allocate(db: Session, payment: Payment, party, amount: Decimal, targets: list, allow_advance: bool) -> None:
    """Spread the amount over the target bills, then the opening balance, then (if allowed) an advance."""
    is_customer = payment.party_type == "customer"
    remaining = amount
    for doc in targets:
        if remaining <= 0:
            break
        due = dec(doc.outstanding_amount)
        if due <= 0:
            continue
        part = min(remaining, due)
        _apply_to_document(doc, part)
        remaining -= part
        db.add(PaymentAllocation(
            payment_id=payment.id,
            sale_id=doc.id if is_customer else None,
            purchase_id=None if is_customer else doc.id,
            amount=part,
        ))

    opening_due = dec(party.opening_due)
    if remaining > 0 and opening_due > 0:
        part = min(remaining, opening_due)
        party.opening_due = opening_due - part
        remaining -= part
        db.add(PaymentAllocation(payment_id=payment.id, amount=part))

    if remaining > 0:
        if not allow_advance:
            raise AppError(
                f"This payment is {remaining} more than what is owed. "
                "Tick 'record as advance' to keep the extra amount on account.",
                400, {"amount": "More than the amount owed."},
            )
        payment.unallocated_amount = remaining


def _reverse_allocations(db: Session, payment: Payment, party) -> None:
    """Undo everything a payment did to invoices and the opening balance. The allocation rows are removed."""
    for alloc in list(payment.allocations):
        part = dec(alloc.amount)
        if alloc.sale_id is not None:
            sale = db.execute(select(Sale).where(Sale.id == alloc.sale_id).with_for_update()).scalar_one()
            _apply_to_document(sale, -part)
        elif alloc.purchase_id is not None:
            purchase = db.execute(select(Purchase).where(Purchase.id == alloc.purchase_id).with_for_update()).scalar_one()
            _apply_to_document(purchase, -part)
        else:
            party.opening_due = dec(party.opening_due) + part
        db.delete(alloc)
    payment.allocations.clear()
    payment.unallocated_amount = Decimal("0")
    db.flush()


def update_payment(db: Session, payment_id: UUID, data: PaymentUpdateIn, user_id: UUID | None) -> Payment:
    """Correct a recorded payment: its amount, date, method, reference, notes or the bill it was applied to.
    The party (customer or supplier) cannot be changed. Invoices are restored and then paid again."""
    payment = db.execute(select(Payment).where(Payment.id == payment_id).with_for_update()).scalar_one_or_none()
    if payment is None:
        raise NotFoundError("Payment")

    is_customer = payment.party_type == "customer"
    if is_customer and data.purchase_id is not None:
        raise AppError("A customer payment cannot be applied to a purchase.")
    if not is_customer and data.sale_id is not None:
        raise AppError("A supplier payment cannot be applied to a sale.")

    try:
        if is_customer:
            party = get_or_404(db, Customer, payment.customer_id, "Customer")
        else:
            party = get_or_404(db, Supplier, payment.supplier_id, "Supplier")
        if not party.is_active:
            raise AppError("This party is inactive, so the payment cannot be changed.")

        old_amount = dec(payment.amount)
        _reverse_allocations(db, payment, party)

        amount = dec(data.amount)
        targets = (_customer_targets(db, party, data, amount) if is_customer
                   else _supplier_targets(db, party, data, amount))

        payment.amount = amount
        payment.payment_date = data.payment_date
        payment.method = data.method
        payment.reference_number = data.reference_number
        payment.notes = data.notes
        db.flush()

        _allocate(db, payment, party, amount, targets, data.allow_advance)
        audit(db, user_id, "update", "payment", payment.id, {
            "payment": payment.payment_number, "old_amount": str(old_amount), "new_amount": str(amount),
            "method": data.method, "date": data.payment_date.isoformat(),
        })
        db.commit()
    except Exception:
        db.rollback()
        raise
    return payment


def get_payment(db: Session, payment_id: UUID) -> dict:
    """One payment with the bill it was applied to (when it was applied to exactly one bill)."""
    payment = get_or_404(db, Payment, payment_id, "Payment")
    sale_ids = {a.sale_id for a in payment.allocations if a.sale_id is not None}
    purchase_ids = {a.purchase_id for a in payment.allocations if a.purchase_id is not None}
    return {
        "payment": payment,
        "sale_id": next(iter(sale_ids)) if len(sale_ids) == 1 else None,
        "purchase_id": next(iter(purchase_ids)) if len(purchase_ids) == 1 else None,
    }


def _customer_targets(db: Session, customer: Customer, data, amount: Decimal) -> list:
    if data.sale_id is not None:
        sale = get_or_404(db, Sale, data.sale_id, "Invoice")
        if sale.customer_id != customer.id or sale.status != "confirmed":
            raise AppError("This invoice does not belong to the customer or is cancelled.")
        if dec(sale.outstanding_amount) <= 0:
            raise AppError("This invoice has nothing outstanding.")
        if amount > dec(sale.outstanding_amount) and not data.allow_advance:
            raise AppError(
                f"Invoice {sale.invoice_number} only has {sale.outstanding_amount} outstanding.",
                400, {"amount": "More than the invoice balance."},
            )
        return [sale]
    return _open_sales(db, customer.id)


def _supplier_targets(db: Session, supplier: Supplier, data, amount: Decimal) -> list:
    if data.purchase_id is not None:
        purchase = get_or_404(db, Purchase, data.purchase_id, "Purchase")
        if purchase.supplier_id != supplier.id or purchase.status != "received":
            raise AppError("This purchase does not belong to the supplier or is not received yet.")
        if dec(purchase.outstanding_amount) <= 0:
            raise AppError("This purchase has nothing outstanding.")
        if amount > dec(purchase.outstanding_amount) and not data.allow_advance:
            raise AppError(
                f"Purchase {purchase.purchase_number} only has {purchase.outstanding_amount} outstanding.",
                400, {"amount": "More than the purchase balance."},
            )
        return [purchase]
    return _open_purchases(db, supplier.id)


def list_payments(db: Session, *, party_type=None, customer_id=None, supplier_id=None, method=None,
                  date_from: date | None = None, date_to: date | None = None, page=1, page_size=25):
    stmt = select(Payment).order_by(Payment.payment_date.desc(), Payment.created_at.desc())
    if party_type:
        stmt = stmt.where(Payment.party_type == party_type)
    if customer_id:
        stmt = stmt.where(Payment.customer_id == customer_id)
    if supplier_id:
        stmt = stmt.where(Payment.supplier_id == supplier_id)
    if method:
        stmt = stmt.where(Payment.method == method)
    if date_from:
        stmt = stmt.where(Payment.payment_date >= date_from)
    if date_to:
        stmt = stmt.where(Payment.payment_date <= date_to)
    return paginate(db, stmt, page, page_size)


def pending_customer_payments(db: Session, limit: int = 10):
    """Confirmed invoices with money still due, oldest first."""
    return db.execute(
        select(Sale).where(Sale.status == "confirmed", Sale.outstanding_amount > 0)
        .order_by(Sale.sale_date).limit(limit)
    ).scalars().all()
