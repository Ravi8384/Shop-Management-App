"""Bill due dates for supplier purchases. Pure functions, no database access."""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

DUE_SOON_DAYS = 7


def due_date_for(bill_date: date, credit_days: int) -> date:
    """The day payment is due: the bill date plus the supplier's credit period."""
    return bill_date + timedelta(days=credit_days)


@dataclass(frozen=True)
class BillState:
    state: str        # paid | overdue | due_soon | open
    days: int | None  # days past due (positive) or days left (negative); None when paid or no due date


def bill_state(due: date | None, outstanding: Decimal, today: date) -> BillState:
    if outstanding <= 0:
        return BillState("paid", None)
    if due is None:
        return BillState("open", None)
    days_past = (today - due).days
    if days_past > 0:
        return BillState("overdue", days_past)
    if -days_past <= DUE_SOON_DAYS:
        return BillState("due_soon", days_past)
    return BillState("open", days_past)
