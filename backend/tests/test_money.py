from decimal import Decimal as D

import pytest

from app.utils.money import line_amounts, outstanding, payment_status, proportional


def test_exclusive_adds_gst_on_top():
    la = line_amounts(D("2"), D("100"), D("0"), D("18"), "exclusive")
    assert (la.taxable, la.gst, la.total) == (D("200.00"), D("36.00"), D("236.00"))


def test_exclusive_discount_reduces_taxable_before_gst():
    la = line_amounts(D("1"), D("1000"), D("100"), D("18"), "exclusive")
    assert la.taxable == D("900.00")
    assert la.gst == D("162.00")
    assert la.total == D("1062.00")


def test_inclusive_backs_gst_out_of_price():
    la = line_amounts(D("1"), D("118"), D("0"), D("18"), "inclusive")
    assert la.total == D("118.00")
    assert la.taxable == D("100.00")
    assert la.gst == D("18.00")
    assert la.taxable + la.gst == la.total


def test_inclusive_rounds_half_up_and_still_adds_up():
    la = line_amounts(D("3"), D("10"), D("0"), D("12"), "inclusive")
    assert la.taxable + la.gst == la.total == D("30.00")


def test_fractional_quantity_for_cable_by_the_meter():
    la = line_amounts(D("2.5"), D("35"), D("0"), D("18"), "exclusive")
    assert la.total == D("103.25")  # 87.50 + 15.75 GST


def test_zero_quantity_rejected():
    with pytest.raises(ValueError):
        line_amounts(D("0"), D("10"), D("0"), D("18"))


def test_discount_larger_than_line_rejected():
    with pytest.raises(ValueError):
        line_amounts(D("1"), D("10"), D("11"), D("18"))


def test_unknown_pricing_mode_rejected():
    with pytest.raises(ValueError):
        line_amounts(D("1"), D("10"), D("0"), D("18"), "weird")


def test_proportional_return_share():
    assert proportional(D("1"), D("4"), D("236.00")) == D("59.00")


def test_outstanding_can_be_negative_as_credit():
    assert outstanding(D("500"), D("600")) == D("-100.00")


@pytest.mark.parametrize("total,paid,status", [
    (D("100"), D("0"), "unpaid"),
    (D("100"), D("40"), "partial"),
    (D("100"), D("100"), "paid"),
    (D("100"), D("120"), "paid"),
    (D("0"), D("0"), "unpaid"),
])
def test_payment_status(total, paid, status):
    assert payment_status(total, paid) == status
