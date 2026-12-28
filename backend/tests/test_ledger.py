from decimal import Decimal as D

from app.utils.ledger import finish_ledger, payment_text


def test_running_balance_ends_at_amount_owed():
    rows = [
        {"date": "2026-01-01", "order": 0, "type": "bill", "reference": "PO-1", "description": "Bill",
         "debit": D("1000.00"), "credit": D("0")},
        {"date": "2026-01-05", "order": 1, "type": "return", "reference": "PR-1", "description": "Return",
         "debit": D("0"), "credit": D("100.00")},
        {"date": "2026-01-10", "order": 2, "type": "payment", "reference": "PMT-1", "description": "Paid",
         "debit": D("0"), "credit": D("600.00")},
    ]
    ledger, closing = finish_ledger(D("200.00"), rows)
    assert closing == D("500.00")
    assert ledger[0]["type"] == "opening" and ledger[0]["balance"] == D("200.00")
    assert [r["balance"] for r in ledger[1:]] == [D("1200.00"), D("1100.00"), D("500.00")]


def test_same_day_bills_come_before_payments():
    rows = [
        {"date": "2026-02-01", "order": 2, "type": "payment", "reference": "P", "description": "",
         "debit": D("0"), "credit": D("50")},
        {"date": "2026-02-01", "order": 0, "type": "bill", "reference": "B", "description": "",
         "debit": D("100"), "credit": D("0")},
    ]
    ledger, closing = finish_ledger(D("0"), rows)
    assert [r["type"] for r in ledger[1:]] == ["bill", "payment"]
    assert closing == D("50")


def test_payment_text_lists_bills_opening_and_advance():
    text = payment_text([("PO-1", D("500")), (None, D("100")), ("PO-2", D("50"))], D("25"))
    assert text == "Applied to PO-1 (500), PO-2 (50), opening balance (100), kept as advance (25)"
    assert payment_text([], D("0")) == "No allocation"
