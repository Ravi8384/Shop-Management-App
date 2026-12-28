"""Customers and suppliers. Outstanding balances are calculated from invoices and payments,
never stored separately, so they cannot drift out of step with the records behind them."""
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.finance import Payment, PaymentAllocation
from app.models.parties import Customer, Supplier
from app.models.purchasing import Purchase, PurchaseReturn
from app.models.selling import Sale, SalesReturn
from app.schemas.operations import CustomerIn, SupplierIn
from app.services.common import audit, dec, get_or_404, ordered, paginate
from app.utils.ledger import finish_ledger, payment_text


def _customer_balance_sq():
    """customer_id -> outstanding (opening dues + confirmed invoices - unallocated advances)."""
    sales = (select(Sale.customer_id.label("cid"), func.sum(Sale.outstanding_amount).label("v"))
             .where(Sale.status == "confirmed", Sale.customer_id.is_not(None))
             .group_by(Sale.customer_id).subquery("cs"))
    advances = (select(Payment.customer_id.label("cid"), func.sum(Payment.unallocated_amount).label("v"))
                .where(Payment.party_type == "customer")
                .group_by(Payment.customer_id).subquery("ca"))
    return sales, advances


def customer_outstanding_map(db: Session, customer_ids=None) -> dict:
    sales, advances = _customer_balance_sq()
    stmt = (select(Customer.id, Customer.opening_due, func.coalesce(sales.c.v, 0),
                   func.coalesce(advances.c.v, 0))
            .outerjoin(sales, sales.c.cid == Customer.id)
            .outerjoin(advances, advances.c.cid == Customer.id))
    if customer_ids is not None:
        stmt = stmt.where(Customer.id.in_(customer_ids))
    return {cid: dec(od) + dec(s) - dec(a) for cid, od, s, a in db.execute(stmt).all()}


def supplier_outstanding_map(db: Session, supplier_ids=None) -> dict:
    purchases = (select(Purchase.supplier_id.label("sid"), func.sum(Purchase.outstanding_amount).label("v"))
                 .where(Purchase.status == "received")
                 .group_by(Purchase.supplier_id).subquery("ps"))
    advances = (select(Payment.supplier_id.label("sid"), func.sum(Payment.unallocated_amount).label("v"))
                .where(Payment.party_type == "supplier")
                .group_by(Payment.supplier_id).subquery("pa"))
    stmt = (select(Supplier.id, Supplier.opening_due, func.coalesce(purchases.c.v, 0),
                   func.coalesce(advances.c.v, 0))
            .outerjoin(purchases, purchases.c.sid == Supplier.id)
            .outerjoin(advances, advances.c.sid == Supplier.id))
    if supplier_ids is not None:
        stmt = stmt.where(Supplier.id.in_(supplier_ids))
    return {sid: dec(od) + dec(p) - dec(a) for sid, od, p, a in db.execute(stmt).all()}


# ---- customers ---------------------------------------------------------------

def list_customers(db: Session, *, q=None, customer_type=None, owing=None, active=None,
                   sort=None, order=None, page=1, page_size=25):
    stmt = select(Customer)
    if q:
        like = f"%{q}%"
        stmt = stmt.where((Customer.name.ilike(like)) | (Customer.mobile.ilike(like)) | (Customer.gstin.ilike(like)))
    if customer_type:
        stmt = stmt.where(Customer.customer_type == customer_type)
    if active is not None:
        stmt = stmt.where(Customer.is_active == active)
    stmt = ordered(stmt, {"name": Customer.name, "type": Customer.customer_type, },
                   sort, order, Customer.name)
    rows, total = paginate(db, stmt, page, page_size)
    customers = [r[0] for r in rows]
    balances = customer_outstanding_map(db, [c.id for c in customers])
    items = [customer_row(c, balances.get(c.id, Decimal("0"))) for c in customers]
    if owing is not None:
        items = [i for i in items if (i["outstanding"] > 0) == owing]
    return items, total


def customer_row(c: Customer, outstanding: Decimal) -> dict:
    return {"id": c.id, "name": c.name, "customer_type": c.customer_type, "mobile": c.mobile,
            "email": c.email, "address": c.address, "gstin": c.gstin,
            "opening_balance": c.opening_balance, "is_active": c.is_active, "outstanding": outstanding}


def customer_detail(db: Session, customer_id: UUID) -> dict:
    c = get_or_404(db, Customer, customer_id, "Customer")
    balance = customer_outstanding_map(db, [c.id]).get(c.id, Decimal("0"))
    total_purchases = db.execute(
        select(func.coalesce(func.sum(Sale.grand_total), 0))
        .where(Sale.customer_id == c.id, Sale.status == "confirmed")).scalar_one()
    total_payments = db.execute(
        select(func.coalesce(func.sum(Payment.amount), 0))
        .where(Payment.customer_id == c.id, Payment.party_type == "customer")).scalar_one()
    recent_sales = db.execute(
        select(Sale).where(Sale.customer_id == c.id)
        .order_by(Sale.sale_date.desc()).limit(10)).scalars().all()
    payments = db.execute(
        select(Payment).where(Payment.customer_id == c.id, Payment.party_type == "customer")
        .order_by(Payment.payment_date.desc(), Payment.created_at.desc()).limit(50)).scalars().all()
    return {
        **customer_row(c, balance),
        "total_purchases": dec(total_purchases), "total_payments": dec(total_payments),
        "recent_sales": recent_sales, "payments": payments,
    }


def save_customer(db: Session, customer: Customer | None, data: CustomerIn, user_id) -> Customer:
    if customer is None:
        customer = Customer(opening_due=data.opening_balance)
        db.add(customer)
    else:
        # Changing the opening balance after payments were made would change what is owed; keep it fixed.
        if dec(data.opening_balance) != dec(customer.opening_balance):
            paid_from_opening = dec(customer.opening_balance) - dec(customer.opening_due)
            if dec(data.opening_balance) < paid_from_opening:
                raise AppError("Opening balance cannot be lower than what has already been paid against it.",
                               400, {"opening_balance": "Too low for the payments already received."})
            customer.opening_due = dec(customer.opening_due) + (dec(data.opening_balance) - dec(customer.opening_balance))
    customer.name = data.name
    customer.customer_type = data.customer_type
    customer.mobile = data.mobile
    customer.email = data.email
    customer.address = data.address
    customer.gstin = data.gstin
    customer.opening_balance = data.opening_balance
    customer.is_active = data.is_active
    db.flush()
    audit(db, user_id, "save", "customer", customer.id, {"name": customer.name})
    db.commit()
    return customer


# ---- suppliers ---------------------------------------------------------------

def list_suppliers(db: Session, *, q=None, owing=None, active=None, sort=None, order=None, page=1, page_size=25):
    stmt = select(Supplier)
    if q:
        like = f"%{q}%"
        stmt = stmt.where((Supplier.name.ilike(like)) | (Supplier.phone.ilike(like)) | (Supplier.gstin.ilike(like)))
    if active is not None:
        stmt = stmt.where(Supplier.is_active == active)
    stmt = ordered(stmt, {"name": Supplier.name}, sort, order, Supplier.name)
    rows, total = paginate(db, stmt, page, page_size)
    suppliers = [r[0] for r in rows]
    balances = supplier_outstanding_map(db, [s.id for s in suppliers])
    items = [supplier_row(s, balances.get(s.id, Decimal("0"))) for s in suppliers]
    if owing is not None:
        items = [i for i in items if (i["outstanding"] > 0) == owing]
    return items, total


def supplier_row(s: Supplier, outstanding: Decimal) -> dict:
    return {"id": s.id, "name": s.name, "contact_person": s.contact_person, "phone": s.phone,
            "email": s.email, "address": s.address, "gstin": s.gstin, "opening_balance": s.opening_balance,
            "payment_terms": s.payment_terms, "credit_days": s.credit_days, "is_active": s.is_active,
            "outstanding": outstanding}


def supplier_detail(db: Session, supplier_id: UUID) -> dict:
    s = get_or_404(db, Supplier, supplier_id, "Supplier")
    balance = supplier_outstanding_map(db, [s.id]).get(s.id, Decimal("0"))
    total_purchases = db.execute(
        select(func.coalesce(func.sum(Purchase.total_amount), 0))
        .where(Purchase.supplier_id == s.id, Purchase.status == "received")).scalar_one()
    total_payments = db.execute(
        select(func.coalesce(func.sum(Payment.amount), 0))
        .where(Payment.supplier_id == s.id, Payment.party_type == "supplier")).scalar_one()
    purchases = db.execute(
        select(Purchase).where(Purchase.supplier_id == s.id)
        .order_by(Purchase.purchase_date.desc()).limit(50)).scalars().all()
    payments = db.execute(
        select(Payment).where(Payment.supplier_id == s.id, Payment.party_type == "supplier")
        .order_by(Payment.payment_date.desc(), Payment.created_at.desc()).limit(50)).scalars().all()
    return {**supplier_row(s, balance), "total_purchases": dec(total_purchases),
            "total_payments": dec(total_payments), "purchases": purchases, "payments": payments}


def save_supplier(db: Session, supplier: Supplier | None, data: SupplierIn, user_id) -> Supplier:
    if supplier is None:
        supplier = Supplier(opening_due=data.opening_balance)
        db.add(supplier)
    else:
        if dec(data.opening_balance) != dec(supplier.opening_balance):
            paid_from_opening = dec(supplier.opening_balance) - dec(supplier.opening_due)
            if dec(data.opening_balance) < paid_from_opening:
                raise AppError("Opening balance cannot be lower than what has already been paid against it.",
                               400, {"opening_balance": "Too low for the payments already made."})
            supplier.opening_due = dec(supplier.opening_due) + (dec(data.opening_balance) - dec(supplier.opening_balance))
    supplier.name = data.name
    supplier.credit_days = data.credit_days
    supplier.contact_person = data.contact_person
    supplier.phone = data.phone
    supplier.email = data.email
    supplier.address = data.address
    supplier.gstin = data.gstin
    supplier.opening_balance = data.opening_balance
    supplier.payment_terms = data.payment_terms
    supplier.is_active = data.is_active
    db.flush()
    audit(db, user_id, "save", "supplier", supplier.id, {"name": supplier.name})
    db.commit()
    return supplier


def customer_statement(db: Session, customer_id: UUID) -> dict:
    """Everything the customer owes or has paid: invoices with paid and remaining amounts, payments by date, returns."""
    c = get_or_404(db, Customer, customer_id, "Customer")
    balance = customer_outstanding_map(db, [c.id]).get(c.id, Decimal("0"))

    sales = db.execute(
        select(Sale).where(Sale.customer_id == c.id).order_by(Sale.sale_date.desc())
    ).scalars().all()

    payment_rows = db.execute(
        select(Payment, PaymentAllocation.amount, Sale.invoice_number)
        .outerjoin(PaymentAllocation, PaymentAllocation.payment_id == Payment.id)
        .outerjoin(Sale, Sale.id == PaymentAllocation.sale_id)
        .where(Payment.customer_id == c.id, Payment.party_type == "customer")
        .order_by(Payment.payment_date.desc(), Payment.created_at.desc())
    ).all()

    return_rows = db.execute(
        select(SalesReturn, Sale.invoice_number)
        .join(Sale, Sale.id == SalesReturn.sale_id)
        .where(Sale.customer_id == c.id)
        .order_by(SalesReturn.return_date.desc())
    ).all()

    confirmed = [s for s in sales if s.status == "confirmed"]
    advance = sum((dec(p.unallocated_amount) for p, _amt, _inv in payment_rows), Decimal("0"))

    return {
        "customer": customer_row(c, balance),
        "summary": {
            "opening_due": dec(c.opening_due),
            "invoiced": sum((dec(s.grand_total) for s in confirmed), Decimal("0")),
            "paid_on_invoices": sum((dec(s.paid_amount) for s in confirmed), Decimal("0")),
            "remaining_on_invoices": sum((dec(s.outstanding_amount) for s in confirmed), Decimal("0")),
            "advance_held": advance,
            "balance": balance,
        },
        "invoices": [{
            "id": s.id, "invoice_number": s.invoice_number, "sale_date": s.sale_date, "status": s.status,
            "payment_status": s.payment_status, "grand_total": s.grand_total, "paid_amount": s.paid_amount,
            "outstanding_amount": s.outstanding_amount,
        } for s in sales],
        "payments": [{
            "id": p.id, "payment_number": p.payment_number, "payment_date": p.payment_date, "method": p.method,
            "reference_number": p.reference_number, "amount": p.amount,
            "unallocated_amount": p.unallocated_amount,
            "applied_to_invoice": inv, "applied_amount": amt,
        } for p, amt, inv in payment_rows],
        "returns": [{
            "id": r.id, "return_number": r.return_number, "return_date": r.return_date,
            "invoice_number": inv, "refund_mode": r.refund_mode, "refund_amount": r.refund_amount,
            "reason": r.reason,
        } for r, inv in return_rows],
        **_customer_ledger(db, c),
    }


# ---- statements (running balance) ---------------------------------------------

def _customer_ledger(db: Session, c: Customer) -> dict:
    sales = db.execute(select(Sale).where(Sale.customer_id == c.id, Sale.status == "confirmed")).scalars().all()
    returns = db.execute(
        select(SalesReturn, Sale.invoice_number)
        .join(Sale, Sale.id == SalesReturn.sale_id)
        .where(Sale.customer_id == c.id, Sale.status == "confirmed")
    ).all()
    payments = db.execute(
        select(Payment).where(Payment.party_type == "customer", Payment.customer_id == c.id)
        .order_by(Payment.payment_date, Payment.created_at)
    ).scalars().all()
    alloc_rows = _allocations_for(db, [p.id for p in payments], "customer")

    rows, opening_paid = [], Decimal("0")
    returned_by_sale: dict = {}
    for ret, _inv in returns:
        returned_by_sale[ret.sale_id] = returned_by_sale.get(ret.sale_id, Decimal("0")) + dec(ret.refund_amount)
    for s in sales:
        gross = dec(s.grand_total) + returned_by_sale.get(s.id, Decimal("0"))
        rows.append({"date": s.sale_date.date(), "order": 0, "type": "bill", "reference": s.invoice_number,
                     "description": "Invoice", "debit": gross, "credit": Decimal("0")})
    for ret, inv in returns:
        rows.append({"date": ret.return_date.date(), "order": 1, "type": "return", "reference": ret.return_number,
                     "description": f"Goods returned against {inv}", "debit": Decimal("0"),
                     "credit": dec(ret.refund_amount)})
        if ret.refund_mode == "refund":
            rows.append({"date": ret.return_date.date(), "order": 1, "type": "refund", "reference": ret.return_number,
                         "description": "Cash refunded to customer", "debit": dec(ret.refund_amount),
                         "credit": Decimal("0")})
    for p in payments:
        allocs = alloc_rows.get(p.id, [])
        opening_paid += sum((dec(a) for ref, a in allocs if ref is None), Decimal("0"))
        rows.append({"date": p.payment_date, "order": 2, "type": "payment", "reference": p.payment_number,
                     "description": payment_text(allocs, dec(p.unallocated_amount)),
                     "debit": Decimal("0"), "credit": dec(p.amount)})
    opening = dec(c.opening_due) + opening_paid
    ledger, closing = finish_ledger(opening, rows)
    return {"ledger": ledger, "ledger_balance": closing}


def _allocations_for(db: Session, payment_ids: list, kind: str) -> dict:
    """payment_id -> [(bill number, or None for the opening balance; amount)]."""
    if not payment_ids:
        return {}
    if kind == "customer":
        stmt = (select(PaymentAllocation.payment_id, Sale.invoice_number, PaymentAllocation.amount)
                .outerjoin(Sale, Sale.id == PaymentAllocation.sale_id))
    else:
        stmt = (select(PaymentAllocation.payment_id, Purchase.purchase_number, PaymentAllocation.amount)
                .outerjoin(Purchase, Purchase.id == PaymentAllocation.purchase_id))
    out: dict = {}
    for pid, ref, amt in db.execute(stmt.where(PaymentAllocation.payment_id.in_(payment_ids))).all():
        out.setdefault(pid, []).append((ref, amt))
    return out


def supplier_statement(db: Session, supplier_id: UUID) -> dict:
    """Every received bill, return and payment with a running balance. Closing balance equals the amount owed."""
    sup = get_or_404(db, Supplier, supplier_id, "Supplier")
    balance = supplier_outstanding_map(db, [sup.id]).get(sup.id, Decimal("0"))

    purchases = db.execute(
        select(Purchase).where(Purchase.supplier_id == sup.id, Purchase.status == "received")
        .order_by(Purchase.purchase_date, Purchase.purchase_number)
    ).scalars().all()
    returns = db.execute(
        select(PurchaseReturn, Purchase.purchase_number)
        .join(Purchase, Purchase.id == PurchaseReturn.purchase_id)
        .where(Purchase.supplier_id == sup.id, Purchase.status == "received")
    ).all()
    payments = db.execute(
        select(Payment).where(Payment.party_type == "supplier", Payment.supplier_id == sup.id)
        .order_by(Payment.payment_date, Payment.created_at)
    ).scalars().all()
    alloc_rows = _allocations_for(db, [p.id for p in payments], "supplier")

    returned_by_purchase: dict = {}
    for ret, _no in returns:
        returned_by_purchase[ret.purchase_id] = returned_by_purchase.get(ret.purchase_id, Decimal("0")) + dec(ret.total_amount)

    rows, opening_paid = [], Decimal("0")
    for p in purchases:
        gross = dec(p.total_amount) + returned_by_purchase.get(p.id, Decimal("0"))
        desc = f"Bill from supplier{' · invoice ' + p.supplier_invoice_no if p.supplier_invoice_no else ''}"
        rows.append({"date": p.purchase_date, "order": 0, "type": "bill", "reference": p.purchase_number,
                     "description": desc, "debit": gross, "credit": Decimal("0")})
    for ret, no in returns:
        rows.append({"date": ret.return_date, "order": 1, "type": "return", "reference": ret.return_number,
                     "description": f"Goods returned against {no}", "debit": Decimal("0"),
                     "credit": dec(ret.total_amount)})
    for pay in payments:
        allocs = alloc_rows.get(pay.id, [])
        opening_paid += sum((dec(a) for ref, a in allocs if ref is None), Decimal("0"))
        rows.append({"date": pay.payment_date, "order": 2, "type": "payment", "reference": pay.payment_number,
                     "description": payment_text(allocs, dec(pay.unallocated_amount)),
                     "debit": Decimal("0"), "credit": dec(pay.amount)})

    opening = dec(sup.opening_due) + opening_paid
    ledger, closing = finish_ledger(opening, rows)
    return {
        "supplier": supplier_row(sup, balance),
        "summary": {
            "opening_due": dec(sup.opening_due),
            "billed": sum((dec(p.total_amount) for p in purchases), Decimal("0")),
            "paid": sum((dec(p.amount) for p in payments), Decimal("0")),
            "advance_held": sum((dec(p.unallocated_amount) for p in payments), Decimal("0")),
            "balance": balance,
        },
        "ledger": ledger,
        "ledger_balance": closing,
    }
