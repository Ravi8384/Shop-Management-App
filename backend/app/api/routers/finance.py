from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require
from app.api.serializers import model_dict, page_out, plain
from app.core.errors import NotFoundError
from app.core.permissions import Permission
from app.db.session import get_db
from app.models.finance import Expense
from app.schemas.operations import ExpenseIn
from app.services import finance_service, report_service

router = APIRouter(prefix="/expenses", tags=["expenses"])


@router.get("/categories")
def categories(_: CurrentUser = Depends(require(Permission.MANAGE_EXPENSES)), db: Session = Depends(get_db)):
    return [model_dict(c) for c in finance_service.list_categories(db)]


@router.get("")
def list_expenses(category_id: int | None = None, date_from: date | None = None, date_to: date | None = None,
                  q: str | None = None, page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
                  _: CurrentUser = Depends(require(Permission.MANAGE_EXPENSES)), db: Session = Depends(get_db)):
    rows, total = finance_service.list_expenses(db, category_id=category_id, date_from=date_from,
                                                date_to=date_to, q=q, page=page, page_size=page_size)
    return page_out(rows, total, page, page_size, lambda r: {**model_dict(r[0]), "category_name": r[1]})


@router.get("/summary")
def summary(year: int = Query(..., ge=2000, le=2100),
            _: CurrentUser = Depends(require(Permission.MANAGE_EXPENSES)), db: Session = Depends(get_db)):
    monthly = report_service.monthly_expenses(db, date(year, 1, 1), date(year, 12, 31))
    return plain({"year": year, "monthly": monthly, "total": sum((m["total"] for m in monthly), 0)})


@router.post("", status_code=201)
def create_expense(body: ExpenseIn, current: CurrentUser = Depends(require(Permission.MANAGE_EXPENSES)),
                   db: Session = Depends(get_db)):
    return model_dict(finance_service.save_expense(db, None, body, current.id))


@router.put("/{expense_id}")
def update_expense(expense_id: UUID, body: ExpenseIn, current: CurrentUser = Depends(require(Permission.MANAGE_EXPENSES)),
                   db: Session = Depends(get_db)):
    expense = db.get(Expense, expense_id)
    if expense is None:
        raise NotFoundError("Expense")
    return model_dict(finance_service.save_expense(db, expense, body, current.id))


@router.delete("/{expense_id}")
def delete_expense(expense_id: UUID, current: CurrentUser = Depends(require(Permission.MANAGE_SETTINGS)),
                   db: Session = Depends(get_db)):
    """Only admins can delete an expense (for example a wrong entry). The deletion is logged."""
    finance_service.delete_expense(db, expense_id, current.id)
    return {"message": "Expense deleted."}
