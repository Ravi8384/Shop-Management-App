import uuid
from datetime import date
from decimal import Decimal as D

import pytest
from pydantic import ValidationError

from app.schemas.auth import LoginIn, UserCreateIn
from app.schemas.catalog import ProductIn
from app.schemas.operations import PaymentIn, SaleIn


def test_login_requires_valid_email_shape():
    with pytest.raises(ValidationError):
        LoginIn(email="not-an-email", password="x")
    assert LoginIn(email=" a@b.co ", password="x").email == "a@b.co"


def test_password_minimum_length_on_create():
    with pytest.raises(ValidationError):
        UserCreateIn(name="Asha", email="a@b.co", password="short", role="cashier")


def test_product_requires_variant_and_unique_skus():
    base = dict(name="Copper wire", category_id=uuid.uuid4(), unit="meter", gst_percent=D("18"))
    with pytest.raises(ValidationError):
        ProductIn(**base, variants=[])
    variant = {"sku": "CW-15-RED", "selling_price": D("30")}
    with pytest.raises(ValidationError):
        ProductIn(**base, variants=[variant, {**variant}])
    ok = ProductIn(**base, variants=[variant, {"sku": "CW-25-RED", "selling_price": D("50")}])
    assert len(ok.variants) == 2


def test_product_unit_must_be_known():
    with pytest.raises(ValidationError):
        ProductIn(name="X y", category_id=uuid.uuid4(), unit="kilogram", gst_percent=D("5"),
                  variants=[{"sku": "A1", "selling_price": D("1")}])


def test_money_has_two_decimal_places():
    with pytest.raises(ValidationError):
        PaymentIn(party_type="customer", customer_id=uuid.uuid4(), amount=D("10.555"),
                  payment_date=date(2026, 12, 28), method="cash")


def test_walk_in_sale_cannot_be_on_credit():
    with pytest.raises(ValidationError):
        SaleIn(items=[{"variant_id": uuid.uuid4(), "quantity": "1"}], payment_method="credit")


def test_customer_payment_cannot_target_a_purchase():
    with pytest.raises(ValidationError):
        PaymentIn(party_type="customer", customer_id=uuid.uuid4(), purchase_id=uuid.uuid4(),
                  amount=D("5"), payment_date=date(2026, 12, 28), method="upi")


def test_supplier_payment_needs_supplier_only():
    with pytest.raises(ValidationError):
        PaymentIn(party_type="supplier", customer_id=uuid.uuid4(), amount=D("5"),
                  payment_date=date(2026, 12, 28), method="bank_transfer")
