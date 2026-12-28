from decimal import Decimal
"""Schemas for inventory, parties, purchasing, selling, payments, people, warranty, settings."""
from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.schemas.common import Money, Pct, Qty

Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]
Ref = Annotated[str, StringConstraints(max_length=100)]
PayMethod = Literal["cash", "upi", "card", "bank_transfer"]
CustomerType = Literal["retail", "wholesale", "electrician", "contractor"]
MonthStr = Annotated[str, StringConstraints(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]


# ---- inventory -------------------------------------------------------------

class AdjustmentIn(BaseModel):
    variant_id: UUID
    adjustment_type: Literal["increase", "decrease", "damaged"]
    quantity: Qty = Field(gt=0)
    reason: Reason
    movement_date: datetime | None = None


class MovementOut(BaseModel):
    id: UUID
    variant_id: UUID
    sku: str
    product_name: str
    movement_type: str
    quantity: Qty
    balance_after: Qty
    reference_type: str | None
    reference_id: UUID | None
    reason: str
    movement_date: datetime


# ---- parties -----------------------------------------------------------------

class CustomerIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
    customer_type: CustomerType = "retail"
    mobile: str = Field(default="", max_length=30)
    email: str = Field(default="", max_length=255)
    address: str = Field(default="", max_length=1000)
    gstin: str = Field(default="", max_length=15)
    opening_balance: Money = Decimal("0")
    is_active: bool = True


class SupplierIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
    contact_person: str = Field(default="", max_length=120)
    phone: str = Field(default="", max_length=30)
    email: str = Field(default="", max_length=255)
    address: str = Field(default="", max_length=1000)
    gstin: str = Field(default="", max_length=15)
    opening_balance: Money = Decimal("0")
    payment_terms: str = Field(default="", max_length=120)
    credit_days: int = Field(default=30, ge=0, le=365)
    is_active: bool = True


# ---- purchasing --------------------------------------------------------------

class PurchaseItemIn(BaseModel):
    variant_id: UUID
    quantity: Qty = Field(gt=0)
    unit_price: Money
    discount_amount: Money = Decimal("0")
    gst_percent: Pct | None = None  # defaults to the product's GST rate


class PurchaseIn(BaseModel):
    supplier_id: UUID
    purchase_date: date
    supplier_invoice_no: str = Field(default="", max_length=60)
    # Leave empty to use the supplier's credit period.
    due_date: date | None = None
    notes: str = Field(default="", max_length=2000)
    items: list[PurchaseItemIn] = Field(min_length=1)
    client_request_id: UUID | None = None


class PurchaseReturnItemIn(BaseModel):
    purchase_item_id: UUID
    quantity: Qty = Field(gt=0)


class PurchaseReturnIn(BaseModel):
    return_date: date
    reason: Reason
    items: list[PurchaseReturnItemIn] = Field(min_length=1)


# ---- selling -----------------------------------------------------------------

class SaleItemIn(BaseModel):
    variant_id: UUID
    quantity: Qty = Field(gt=0)
    unit_price: Money | None = None  # defaults to the variant's selling price
    discount_amount: Money = Decimal("0")


class SaleIn(BaseModel):
    customer_id: UUID | None = None  # None = walk-in
    pricing_mode: Literal["exclusive", "inclusive"] = "exclusive"
    items: list[SaleItemIn] = Field(min_length=1)
    payment_method: PayMethod | Literal["credit"] = "cash"
    amount_paid: Money = Decimal("0")
    reference_number: Ref = ""
    notes: str = Field(default="", max_length=2000)
    client_request_id: UUID | None = None

    @model_validator(mode="after")
    def check_payment(self):
        if self.customer_id is None and self.payment_method == "credit":
            raise ValueError("Walk-in sales cannot be on credit. Choose a customer.")
        return self


class SaleCancelIn(BaseModel):
    reason: Reason


class SalesReturnItemIn(BaseModel):
    sale_item_id: UUID
    quantity: Qty = Field(gt=0)
    condition: Literal["saleable", "damaged"]


class SalesReturnIn(BaseModel):
    return_date: datetime | None = None
    reason: Reason
    refund_mode: Literal["refund", "credit"]
    items: list[SalesReturnItemIn] = Field(min_length=1)


# ---- payments ----------------------------------------------------------------

class PaymentUpdateIn(BaseModel):
    """Correction of a recorded payment. The customer or supplier stays the same."""
    amount: Money = Field(gt=0)
    payment_date: date
    method: PayMethod
    reference_number: Ref = ""
    notes: str = Field(default="", max_length=2000)
    sale_id: UUID | None = None
    purchase_id: UUID | None = None
    allow_advance: bool = False


class PaymentIn(BaseModel):
    party_type: Literal["customer", "supplier"]
    customer_id: UUID | None = None
    supplier_id: UUID | None = None
    amount: Money = Field(gt=0)
    payment_date: date
    method: PayMethod
    reference_number: Ref = ""
    notes: str = Field(default="", max_length=2000)
    sale_id: UUID | None = None      # optional: apply to a specific invoice
    purchase_id: UUID | None = None  # optional: apply to a specific purchase
    allow_advance: bool = False      # explicit advance: amount above what is owed is kept on account
    client_request_id: UUID | None = None

    @model_validator(mode="after")
    def check_party(self):
        if self.party_type == "customer":
            if self.customer_id is None or self.supplier_id is not None:
                raise ValueError("A customer payment needs customer_id only.")
            if self.purchase_id is not None:
                raise ValueError("A customer payment cannot be applied to a purchase.")
        else:
            if self.supplier_id is None or self.customer_id is not None:
                raise ValueError("A supplier payment needs supplier_id only.")
            if self.sale_id is not None:
                raise ValueError("A supplier payment cannot be applied to a sale.")
        return self


# ---- expenses ----------------------------------------------------------------

class ExpenseIn(BaseModel):
    category_id: int
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=255)]
    amount: Money = Field(gt=0)
    expense_date: date
    payment_method: PayMethod = "cash"


# ---- staff -------------------------------------------------------------------

class EmployeeIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
    mobile: str = Field(default="", max_length=30)
    email: str = Field(default="", max_length=255)
    address: str = Field(default="", max_length=1000)
    designation: str = Field(default="", max_length=80)
    joining_date: date
    monthly_salary: Money = Decimal("0")
    status: Literal["active", "inactive"] = "active"


class AttendanceRecordIn(BaseModel):
    employee_id: UUID
    status: Literal["present", "absent", "half_day"]


class AttendanceBulkIn(BaseModel):
    attendance_date: date
    records: list[AttendanceRecordIn] = Field(min_length=1)


class SalaryPaymentIn(BaseModel):
    employee_id: UUID
    salary_month: MonthStr
    amount: Money = Field(gt=0)
    payment_date: date
    payment_method: PayMethod = "cash"
    notes: str = Field(default="", max_length=2000)


# ---- warranty ----------------------------------------------------------------

class WarrantyIn(BaseModel):
    variant_id: UUID
    customer_id: UUID | None = None
    sale_id: UUID | None = None
    purchase_date: date
    duration_months: int = Field(ge=1, le=120)
    serial_number: str = Field(default="", max_length=100)


class ClaimIn(BaseModel):
    claim_date: date
    issue_description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=2000)]


class ClaimUpdateIn(BaseModel):
    status: Literal["under_review", "approved", "rejected", "repaired", "replaced", "closed"]
    resolution_notes: str = Field(default="", max_length=2000)


# ---- settings ----------------------------------------------------------------

class ShopSettingsIn(BaseModel):
    shop_name: str = Field(min_length=2, max_length=200)
    owner_name: str = Field(default="", max_length=120)
    phone: str = Field(default="", max_length=30)
    email: str = Field(default="", max_length=255)
    address: str = Field(default="", max_length=1000)
    gstin: str = Field(default="", max_length=15)
    logo_url: str = Field(default="", max_length=500)
    invoice_prefix: str = Field(default="INV", min_length=1, max_length=10)
    purchase_prefix: str = Field(default="PUR", min_length=1, max_length=10)
    invoice_footer: str = Field(default="", max_length=500)
    terms_and_conditions: str = Field(default="", max_length=2000)
    default_gst_percent: Pct = Decimal("18")
    default_min_stock: Qty = Decimal("5")
    default_unit: Literal["piece", "meter", "roll", "box", "packet", "bundle"] = "piece"
    default_pricing_mode: Literal["exclusive", "inclusive"] = "exclusive"
    credit_days: int = Field(default=30, ge=0, le=365)  # invoices older than this are overdue


# ---- supplier warranty returns ---------------------------------------------

class SupplierWarrantySendIn(BaseModel):
    """Warranty items handed to a supplier. They leave our stock and stay with the supplier."""
    variant_id: UUID
    quantity: Qty = Field(gt=0)
    sent_date: date
    reason: str = Field(default="", max_length=500)
    notes: str = Field(default="", max_length=2000)


class SupplierWarrantyReceiveIn(BaseModel):
    """Items the supplier sends back. Can be partial; each receipt is recorded separately."""
    quantity: Qty = Field(gt=0)
    received_date: date
    notes: str = Field(default="", max_length=2000)

