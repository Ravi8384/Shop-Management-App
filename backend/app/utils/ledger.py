"""Statement ledgers: bills and returns as debits or credits, payments as credits, and a running balance.
Pure functions (no database), so the arithmetic can be tested on its own."""
from decimal import Decimal


def finish_ledger(opening: Decimal, rows: list[dict]) -> tuple[list[dict], Decimal]:
    """Sort the rows by date (bills first, then returns, then payments on the same day) and add a running balance."""
    rows = sorted(rows, key=lambda r: (r["date"], r["order"]))
    balance = opening
    out = [{"date": None, "type": "opening", "reference": "", "description": "Opening balance",
            "debit": opening, "credit": Decimal("0"), "balance": opening}]
    for r in rows:
        balance = balance + r["debit"] - r["credit"]
        out.append({k: r[k] for k in ("date", "type", "reference", "description", "debit", "credit")} | {"balance": balance})
    return out, balance


def payment_text(allocs: list[tuple[str | None, Decimal]], advance: Decimal) -> str:
    """Plain words for what one payment paid: bills, the opening balance and any advance kept."""
    parts = [f"{ref} ({Decimal(a)})" for ref, a in allocs if ref is not None]
    opening = sum((Decimal(a) for ref, a in allocs if ref is None), Decimal("0"))
    if opening > 0:
        parts.append(f"opening balance ({opening})")
    if advance > 0:
        parts.append(f"kept as advance ({advance})")
    return "Applied to " + ", ".join(parts) if parts else "No allocation"
