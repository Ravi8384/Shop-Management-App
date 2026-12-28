from datetime import date
from decimal import Decimal

from app.utils.dates import bill_state, due_date_for


def test_due_date_adds_credit_days():
    assert due_date_for(date(2026, 12, 1), 30) == date(2026, 12, 31)
    assert due_date_for(date(2026, 12, 15), 30) == date(2027, 1, 14)


def test_zero_credit_days_is_due_on_bill_date():
    assert due_date_for(date(2026, 12, 1), 0) == date(2026, 12, 1)


def test_paid_bill_is_paid_whatever_the_date():
    state = bill_state(date(2026, 1, 1), Decimal("0"), date(2026, 12, 28))
    assert state.state == "paid" and state.days is None


def test_unpaid_past_due_is_overdue_with_days():
    state = bill_state(date(2026, 12, 20), Decimal("500"), date(2026, 12, 28))
    assert state.state == "overdue" and state.days == 8


def test_due_within_a_week_is_due_soon():
    state = bill_state(date(2027, 1, 2), Decimal("500"), date(2026, 12, 28))
    assert state.state == "due_soon" and state.days == -5


def test_due_later_is_open():
    state = bill_state(date(2027, 2, 1), Decimal("500"), date(2026, 12, 28))
    assert state.state == "open"


def test_no_due_date_is_open():
    assert bill_state(None, Decimal("500"), date(2026, 12, 28)).state == "open"
