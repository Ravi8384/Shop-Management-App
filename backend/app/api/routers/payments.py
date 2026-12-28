from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require
from app.api.serializers import model_dict, page_out, plain
from app.core.errors import AppError
from app.core.permissions import Permission, has_permission
from app.db.session import get_db
from app.models.parties import Customer, Supplier
from app.models.selling import Sale
from app.schemas.operations import PaymentIn, PaymentUpdateIn
from app.services import parties_service, payment_service
from app.services.common import get_settings
from app.utils.money import r2
from app.services.common import dec
from app.models.parties import Customer as CustomerModel

router = APIRouter(prefix="/payments", tags=["payments"])


@router.get("")
def list_payments(party_type: str | None = Query(None, pattern="^(customer|supplier)$"),
                  customer_id: UUID | None = None, supplier_id: UUID | None = None,
                  method: str | None = Query(None, pattern="^(cash|upi|card|bank_transfer)$"),
                  date_from: date | None = None, date_to: date | None = None,
                  page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
                  current: CurrentUser = Depends(require(Permission.RECORD_PAYMENTS)), db: Session = Depends(get_db)):
    if party_type == "supplier" and not has_permission(current.role, Permission.MANAGE_PURCHASES):
        raise AppError("You do not have permission to view supplier payments.", 403)
    rows, total = payment_service.list_payments(db, party_type=party_type, customer_id=customer_id,
                                                supplier_id=supplier_id, method=method, date_from=date_from,
                                                date_to=date_to, page=page, page_size=page_size)
    return page_out(rows, total, page, page_size, lambda r: model_dict(r[0]))


@router.post("", status_code=201)
def record_payment(body: PaymentIn, current: CurrentUser = Depends(require(Permission.RECORD_PAYMENTS)),
                   db: Session = Depends(get_db)):
    if body.party_type == "supplier" and not has_permission(current.role, Permission.MANAGE_PURCHASES):
        raise AppError("Only managers and admins can pay suppliers.", 403)
    payment = payment_service.record_payment(db, body, current.id)
    return model_dict(payment)


@router.get("/dues")
def dues(party_type: str = Query("customer", pattern="^(customer|supplier)$"),
         current: CurrentUser = Depends(require(Permission.RECORD_PAYMENTS)), db: Session = Depends(get_db)):
    """Parties that still owe money (customers) or are owed money (suppliers)."""
    if party_type == "supplier":
        if not has_permission(current.role, Permission.MANAGE_PURCHASES):
            raise AppError("You do not have permission to view supplier dues.", 403)
        items, _ = parties_service.list_suppliers(db, owing=True, page=1, page_size=100)
    else:
        items, _ = parties_service.list_customers(db, owing=True, page=1, page_size=100)
    return plain(sorted(items, key=lambda i: i["outstanding"], reverse=True))


@router.get("/overdue")
def overdue_invoices(current: CurrentUser = Depends(require(Permission.RECORD_PAYMENTS)), db: Session = Depends(get_db)):
    """Invoices still unpaid after the credit period set in Settings (credit_days)."""
    from datetime import UTC, datetime, timedelta
    days = int(get_settings(db)["credit_days"])
    cutoff = datetime.now(UTC) - timedelta(days=days)
    rows = db.execute(
        select(Sale, Customer.name).join(Customer, Customer.id == Sale.customer_id)
        .where(Sale.status == "confirmed", Sale.outstanding_amount > 0, Sale.sale_date < cutoff)
        .order_by(Sale.sale_date)
    ).all()
    return plain([{"sale_id": s.id, "invoice_number": s.invoice_number, "customer_name": n,
                   "sale_date": s.sale_date, "outstanding": r2(s.outstanding_amount),
                   "days_overdue": (datetime.now(UTC) - s.sale_date).days - days} for s, n in rows])


def _payment_detail(db: Session, payment_id: UUID) -> dict:
    d = payment_service.get_payment(db, payment_id)
    payment = d["payment"]
    # allow_advance mirrors whether an advance is currently held, so editing keeps it as it was.
    return plain({**model_dict(payment), "sale_id": d["sale_id"], "purchase_id": d["purchase_id"],
                  "allow_advance": dec(payment.unallocated_amount) > 0})


def _check_party_permission(party_type: str, current: CurrentUser) -> None:
    if party_type == "supplier" and not has_permission(current.role, Permission.MANAGE_PURCHASES):
        raise AppError("Only managers and admins can change supplier payments.", 403)


@router.get("/{payment_id}")
def get_payment(payment_id: UUID, current: CurrentUser = Depends(require(Permission.RECORD_PAYMENTS)),
                db: Session = Depends(get_db)):
    detail = _payment_detail(db, payment_id)
    _check_party_permission(detail["party_type"], current)
    return detail


@router.put("/{payment_id}")
def update_payment(payment_id: UUID, body: PaymentUpdateIn,
                   current: CurrentUser = Depends(require(Permission.RECORD_PAYMENTS)), db: Session = Depends(get_db)):
    existing = payment_service.get_payment(db, payment_id)
    _check_party_permission(existing["payment"].party_type, current)
    payment_service.update_payment(db, payment_id, body, current.id)
    return _payment_detail(db, payment_id)

