"""Database sequences give gap-tolerant, race-free document numbers (INV-000001 ...)."""
from sqlalchemy import Sequence, select
from sqlalchemy.orm import Session

INVOICE_SEQ = Sequence("invoice_number_seq", start=1)
PURCHASE_SEQ = Sequence("purchase_number_seq", start=1)
SALES_RETURN_SEQ = Sequence("sales_return_number_seq", start=1)
PURCHASE_RETURN_SEQ = Sequence("purchase_return_number_seq", start=1)
PAYMENT_SEQ = Sequence("payment_number_seq", start=1)
WARRANTY_SEQ = Sequence("warranty_number_seq", start=1)
EMPLOYEE_SEQ = Sequence("employee_code_seq", start=1)
SUPPLIER_WARRANTY_SEQ = Sequence("supplier_warranty_return_number_seq", start=1)

ALL_SEQUENCES = [
    INVOICE_SEQ, PURCHASE_SEQ, SALES_RETURN_SEQ, PURCHASE_RETURN_SEQ,
    PAYMENT_SEQ, WARRANTY_SEQ, EMPLOYEE_SEQ, SUPPLIER_WARRANTY_SEQ,
]


def next_number(db: Session, seq: Sequence, prefix: str) -> str:
    value = db.execute(select(seq.next_value())).scalar_one()
    return f"{prefix}-{value:06d}"
