from datetime import date
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.finance import Expense, ExpenseCategory
from app.schemas.operations import ExpenseIn
from app.services.common import audit, dec, get_or_404, paginate


def list_categories(db: Session):
    return db.execute(select(ExpenseCategory).order_by(ExpenseCategory.name)).scalars().all()


def _check_category(db: Session, category_id: int) -> None:
    if db.get(ExpenseCategory, category_id) is None:
        raise AppError("Choose a valid expense category.", 400, {"category_id": "Choose a valid category."})


def list_expenses(db: Session, *, category_id=None, date_from: date | None = None,
                  date_to: date | None = None, q=None, page=1, page_size=25):
    stmt = (select(Expense, ExpenseCategory.name)
            .join(ExpenseCategory, ExpenseCategory.id == Expense.category_id)
            .order_by(Expense.expense_date.desc(), Expense.created_at.desc()))
    if category_id:
        stmt = stmt.where(Expense.category_id == category_id)
    if date_from:
        stmt = stmt.where(Expense.expense_date >= date_from)
    if date_to:
        stmt = stmt.where(Expense.expense_date <= date_to)
    if q:
        stmt = stmt.where(Expense.description.ilike(f"%{q}%"))
    return paginate(db, stmt, page, page_size)


def save_expense(db: Session, expense: Expense | None, data: ExpenseIn, user_id: UUID | None) -> Expense:
    _check_category(db, data.category_id)
    if expense is None:
        expense = Expense(recorded_by_id=user_id)
        db.add(expense)
    expense.category_id = data.category_id
    expense.description = data.description
    expense.amount = data.amount
    expense.expense_date = data.expense_date
    expense.payment_method = data.payment_method
    db.flush()
    audit(db, user_id, "save", "expense", expense.id, {"amount": str(data.amount), "description": data.description})
    db.commit()
    return expense


def delete_expense(db: Session, expense_id: UUID, user_id: UUID | None) -> None:
    expense = get_or_404(db, Expense, expense_id, "Expense")
    audit(db, user_id, "delete", "expense", expense.id,
          {"amount": str(expense.amount), "description": expense.description})
    db.delete(expense)
    db.commit()


def expense_total(db: Session, date_from: date, date_to: date) -> object:
    return dec(db.execute(
        select(func.coalesce(func.sum(Expense.amount), 0))
        .where(Expense.expense_date >= date_from, Expense.expense_date <= date_to)
    ).scalar_one())
