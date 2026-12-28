"""Money and GST rules. Pure Python so the business rules can be unit tested without a database.

All amounts are rounded to 2 decimal places, half-up, one line at a time, and totals are sums of
the rounded lines. That way the invoice always adds up to what is printed on each line.
"""
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

ZERO = Decimal("0")
HUNDRED = Decimal("100")
CENT = Decimal("0.01")


def r2(value: Decimal) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class LineAmounts:
    taxable: Decimal   # amount before GST, after discount
    gst: Decimal
    total: Decimal     # taxable + gst


def line_amounts(
    quantity: Decimal,
    unit_price: Decimal,
    discount: Decimal,
    gst_percent: Decimal,
    pricing_mode: str = "exclusive",
) -> LineAmounts:
    """Work out one line.

    exclusive: unit_price is before GST. GST is added on top of the discounted amount.
    inclusive: unit_price already includes GST. The GST part is backed out of the discounted amount.
    """
    if quantity <= ZERO:
        raise ValueError("Quantity must be greater than zero.")
    if unit_price < ZERO or discount < ZERO:
        raise ValueError("Prices and discounts cannot be negative.")
    rate = Decimal(gst_percent) / HUNDRED
    gross = r2(Decimal(quantity) * Decimal(unit_price)) - r2(discount)
    if gross < ZERO:
        raise ValueError("The discount is more than the line amount.")

    if pricing_mode == "inclusive":
        taxable = r2(gross / (Decimal(1) + rate))
        gst = gross - taxable
        return LineAmounts(taxable=taxable, gst=gst, total=gross)

    if pricing_mode != "exclusive":
        raise ValueError("Pricing mode must be 'exclusive' or 'inclusive'.")
    gst = r2(gross * rate)
    return LineAmounts(taxable=gross, gst=gst, total=gross + gst)


def proportional(part_qty: Decimal, full_qty: Decimal, full_amount: Decimal) -> Decimal:
    """Share of a line amount for a partial quantity (used by returns)."""
    if full_qty <= ZERO:
        return ZERO
    return r2(full_amount * Decimal(part_qty) / Decimal(full_qty))


def outstanding(total: Decimal, paid: Decimal) -> Decimal:
    """Outstanding can go negative: a negative value is credit owed to the party."""
    return r2(Decimal(total) - Decimal(paid))


def payment_status(total: Decimal, paid: Decimal) -> str:
    if total > ZERO and paid >= total:
        return "paid"
    if paid > ZERO:
        return "partial"
    return "unpaid"
