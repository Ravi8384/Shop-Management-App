from datetime import date, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_current_user, require
from app.api.serializers import plain
from app.core.permissions import Permission, has_permission
from app.core.errors import AppError
from app.db.session import get_db
from app.services import report_service, inventory_service

router = APIRouter(tags=["reports"])


def _range(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    today = date.today()
    d_to = date_to or today
    d_from = date_from or (d_to - timedelta(days=30))
    if d_from > d_to:
        raise AppError("The start date must be on or before the end date.", 400, {"date_from": "Start is after end."})
    return d_from, d_to


def _respond(rows: list[dict], format: str, name: str):
    if format == "csv":
        headers = list(rows[0].keys()) if rows else []
        body = report_service.to_csv(headers, [[r[h] for h in headers] for r in rows])
        return Response(content=body, media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})
    return plain(rows)


def _operational(current: CurrentUser) -> None:
    if not has_permission(current.role, Permission.VIEW_OPERATIONAL):
        raise AppError("You do not have permission to view this report.", 403)


def _financial(current: CurrentUser) -> None:
    if not has_permission(current.role, Permission.VIEW_FINANCIAL):
        raise AppError("Only admins can view financial reports.", 403)


@router.get("/reports/sales")
def sales_report(date_from: date | None = None, date_to: date | None = None,
                 group: str = Query("day", pattern="^(day|month)$"), format: str = Query("json", pattern="^(json|csv)$"),
                 current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    _operational(current)
    d_from, d_to = _range(date_from, date_to)
    return _respond(report_service.sales_report(db, d_from, d_to, group), format, "sales")


@router.get("/reports/sales-by-product")
def sales_by_product(date_from: date | None = None, date_to: date | None = None,
                     format: str = Query("json", pattern="^(json|csv)$"),
                     current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    _financial(current)  # includes cost and gross profit
    d_from, d_to = _range(date_from, date_to)
    return _respond(report_service.sales_by_product(db, d_from, d_to), format, "sales-by-product")


@router.get("/reports/sales-by-customer")
def sales_by_customer(date_from: date | None = None, date_to: date | None = None,
                      format: str = Query("json", pattern="^(json|csv)$"),
                      current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    _operational(current)
    d_from, d_to = _range(date_from, date_to)
    return _respond(report_service.sales_by_customer(db, d_from, d_to), format, "sales-by-customer")


@router.get("/reports/purchases")
def purchases_report(date_from: date | None = None, date_to: date | None = None,
                     format: str = Query("json", pattern="^(json|csv)$"),
                     current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    _operational(current)
    d_from, d_to = _range(date_from, date_to)
    return _respond(report_service.purchases_monthly(db, d_from, d_to), format, "purchases")


@router.get("/reports/purchases-by-supplier")
def purchases_by_supplier(date_from: date | None = None, date_to: date | None = None,
                          format: str = Query("json", pattern="^(json|csv)$"),
                          current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    _operational(current)
    d_from, d_to = _range(date_from, date_to)
    return _respond(report_service.purchases_by_supplier(db, d_from, d_to), format, "purchases-by-supplier")


@router.get("/reports/inventory")
def inventory_report(stock_status: str | None = Query(None, pattern="^(in_stock|low_stock|out_of_stock)$"),
                     q: str | None = None, format: str = Query("json", pattern="^(json|csv)$"),
                     current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    _operational(current)
    rows = report_service.inventory_rows(db, stock_status, None, q)
    return _respond(rows, format, "inventory")


@router.get("/reports/valuation")
def valuation(current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    _financial(current)
    return plain(report_service.inventory_valuation(db))


@router.get("/reports/stock-movements")
def stock_movements(date_from: date | None = None, date_to: date | None = None, movement_type: str | None = None,
                    page: int = Query(1, ge=1), page_size: int = Query(100, ge=1, le=500),
                    current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    _operational(current)
    d_from, d_to = _range(date_from, date_to)
    rows, total = inventory_service.list_movements(db, None, movement_type, d_from, d_to, page, page_size)
    return plain({"total": total, "items": [
        {"movement_date": m.movement_date, "sku": sku, "product_name": name, "movement_type": m.movement_type,
         "quantity": m.quantity, "balance_after": m.balance_after, "reason": m.reason}
        for m, sku, name in rows]})


@router.get("/reports/customer-outstanding")
def customer_outstanding(format: str = Query("json", pattern="^(json|csv)$"),
                         current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    _financial(current)
    return _respond(report_service.customer_outstanding_report(db), format, "customer-outstanding")


@router.get("/reports/supplier-outstanding")
def supplier_outstanding(format: str = Query("json", pattern="^(json|csv)$"),
                         current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    _financial(current)
    return _respond(report_service.supplier_outstanding_report(db), format, "supplier-outstanding")


@router.get("/reports/expenses")
def expenses_report(date_from: date | None = None, date_to: date | None = None,
                    format: str = Query("json", pattern="^(json|csv)$"),
                    current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    _financial(current)
    d_from, d_to = _range(date_from, date_to)
    return _respond(report_service.monthly_expenses(db, d_from, d_to), format, "expenses")


@router.get("/reports/profit-loss")
def profit_loss(date_from: date | None = None, date_to: date | None = None,
                current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    _financial(current)
    d_from, d_to = _range(date_from, date_to)
    return plain({"date_from": d_from, "date_to": d_to,
                  **report_service.profit_and_loss(db, d_from, d_to)})


@router.get("/dashboard/summary")
def dashboard_summary(current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    data = report_service.dashboard(db)
    if not has_permission(current.role, Permission.VIEW_FINANCIAL):
        # Financial figures are for admins only.
        for key in ("customer_outstanding", "supplier_outstanding", "monthly_expenses",
                    "estimated_gross_profit_month"):
            data.pop(key, None)
    return plain(data)


@router.get("/dashboard/sales-chart")
def sales_chart(period: str = Query("daily", pattern="^(daily|monthly)$"),
                current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    data = report_service.dashboard(db)
    return plain(data["daily_sales"] if period == "daily" else data["monthly_sales_trend"])
