from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_current_user, require
from app.api.serializers import model_dict, page_out, plain
from app.core.permissions import Permission, has_permission
from app.core.errors import AppError
from app.db.session import get_db
from app.models.parties import Customer
from app.models.selling import Sale
from app.schemas.operations import SaleCancelIn, SaleIn, SalesReturnIn
from app.services import sale_service
from app.services.common import get_or_404, get_settings
from app.utils.invoice_pdf import build_invoice_pdf

router = APIRouter(prefix="/sales", tags=["sales"])


def _can_see_all_sales(current: CurrentUser) -> bool:
    return has_permission(current.role, Permission.MANAGE_SALES)


def _detail(db: Session, sale_id: UUID) -> dict:
    d = sale_service.sale_detail(db, sale_id)
    customer = d["customer"]
    return plain({
        **model_dict(d["sale"], customer_name=customer.name if customer else "Walk-in customer"),
        "customer": model_dict(customer) if customer else None,
        "lines": [model_dict(item, sku=sku, product_name=name) for item, sku, name in d["lines"]],
        "payments": [{**model_dict(p), "amount_applied": str(amt)} for p, amt in d["payments"]],
        "returns": [model_dict(r) for r in d["returns"]],
    })


@router.get("")
def list_sales(q: str | None = None, customer_id: UUID | None = None, customer_type: str | None = None,
               status: str | None = Query(None, pattern="^(confirmed|cancelled)$"),
               payment: str | None = Query(None, pattern="^(unpaid|partial|paid)$"),
               date_from: date | None = None, date_to: date | None = None,
               page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
               current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    if not (has_permission(current.role, Permission.VIEW_OWN_SALES)):
        raise AppError("You do not have permission to view sales.", 403)
    rows, total = sale_service.list_sales(
        db, q=q, customer_id=customer_id, customer_type=customer_type, status=status, payment=payment,
        date_from=date_from, date_to=date_to,
        created_by_id=None if _can_see_all_sales(current) else current.id,
        page=page, page_size=page_size)
    return page_out(rows, total, page, page_size,
                    lambda r: {**model_dict(r[0]), "customer_name": r[1] or "Walk-in customer"})


@router.post("", status_code=201)
def create_sale(body: SaleIn, current: CurrentUser = Depends(require(Permission.CREATE_SALES)),
                db: Session = Depends(get_db)):
    sale = sale_service.create_sale(db, body, current.id)
    return _detail(db, sale.id)


@router.get("/{sale_id}")
def get_sale(sale_id: UUID, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    if not has_permission(current.role, Permission.VIEW_OWN_SALES):
        raise AppError("You do not have permission to view sales.", 403)
    detail = _detail(db, sale_id)
    if not _can_see_all_sales(current) and detail["created_by_id"] != str(current.id):
        raise HTTPException(status_code=404, detail="Invoice was not found.")  # do not reveal other invoices
    return detail


@router.post("/{sale_id}/cancel")
def cancel_sale(sale_id: UUID, body: SaleCancelIn, current: CurrentUser = Depends(require(Permission.MANAGE_SALES)),
                db: Session = Depends(get_db)):
    sale_service.cancel_sale(db, sale_id, body.reason, current.id)
    return _detail(db, sale_id)


@router.post("/{sale_id}/returns", status_code=201)
def sales_return(sale_id: UUID, body: SalesReturnIn, current: CurrentUser = Depends(require(Permission.MANAGE_SALES)),
                 db: Session = Depends(get_db)):
    ret = sale_service.sales_return(db, sale_id, body, current.id)
    return _detail(db, sale_id) | {"return": model_dict(ret)}


@router.get("/{sale_id}/invoice.pdf")
def invoice_pdf(sale_id: UUID, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    if not has_permission(current.role, Permission.VIEW_OWN_SALES):
        raise AppError("You do not have permission to view sales.", 403)
    d = sale_service.sale_detail(db, sale_id)
    sale = d["sale"]
    if not _can_see_all_sales(current) and sale.created_by_id != current.id:
        raise HTTPException(status_code=404, detail="Invoice was not found.")
    customer = d["customer"]
    customer_lines = [customer.name] if customer else ["Walk-in customer"]
    if customer:
        customer_lines += [x for x in [customer.mobile, customer.address, f"GSTIN: {customer.gstin}" if customer.gstin else ""] if x]
    lines = [{
        "sku": sku, "name": product_name, "quantity": str(item.quantity), "unit_price": item.unit_price,
        "discount_amount": item.discount_amount, "taxable_amount": item.taxable_amount,
        "gst_percent": item.gst_percent, "gst_amount": item.gst_amount, "line_total": item.line_total,
    } for item, sku, product_name in d["lines"]]
    settings = get_settings(db)
    pdf = build_invoice_pdf(
        shop={k: settings.get(k, "") for k in ("shop_name", "address", "phone", "gstin", "invoice_footer", "terms_and_conditions")},
        invoice={"invoice_number": sale.invoice_number, "sale_date": sale.sale_date.isoformat()},
        customer_lines=customer_lines, lines=lines,
        totals={"taxable": sale.taxable_total, "gst": sale.gst_total, "discount": sale.discount_total,
                "grand_total": sale.grand_total, "paid": sale.paid_amount, "outstanding": sale.outstanding_amount},
        payments=[{"payment_date": p.payment_date.isoformat(), "method": p.method, "payment_number": p.payment_number,
                   "amount": amt} for p, amt in d["payments"]],
    )
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{sale.invoice_number}.pdf"'})


def _product_name_for(db: Session, variant_id) -> str:
    from app.models.catalog import Product, ProductVariant
    return db.query(Product.name).join(ProductVariant, ProductVariant.product_id == Product.id) \
        .filter(ProductVariant.id == variant_id).scalar() or ""
