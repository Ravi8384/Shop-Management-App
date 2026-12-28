"""Warranty items left with suppliers: returns, receipts and their number sequence.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-28

Fresh databases already get these tables from 0001 (it builds tables from the current models),
so each step checks first and only creates what is missing.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _tables() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    existing = _tables()

    if "supplier_warranty_returns" not in existing:
        op.create_table(
            "supplier_warranty_returns",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("return_number", sa.String(30), nullable=False, unique=True),
            sa.Column("supplier_id", sa.Uuid(), sa.ForeignKey("suppliers.id"), nullable=False),
            sa.Column("variant_id", sa.Uuid(), sa.ForeignKey("product_variants.id"), nullable=False),
            sa.Column("quantity", sa.Numeric(14, 3), nullable=False),
            sa.Column("received_quantity", sa.Numeric(14, 3), nullable=False, server_default="0"),
            sa.Column("sent_date", sa.Date(), nullable=False),
            sa.Column("status", sa.String(20), nullable=False, server_default="with_supplier"),
            sa.Column("reason", sa.Text(), nullable=False, server_default=""),
            sa.Column("notes", sa.Text(), nullable=False, server_default=""),
            sa.Column("created_by_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )
        op.create_index("ix_supplier_warranty_returns_supplier_id", "supplier_warranty_returns", ["supplier_id"])
        op.create_index("ix_supplier_warranty_returns_variant_id", "supplier_warranty_returns", ["variant_id"])
        op.create_index("ix_supplier_warranty_returns_sent_date", "supplier_warranty_returns", ["sent_date"])
        op.create_index("ix_supplier_warranty_returns_status", "supplier_warranty_returns", ["status"])

    if "supplier_warranty_receipts" not in existing:
        op.create_table(
            "supplier_warranty_receipts",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("return_id", sa.Uuid(), sa.ForeignKey("supplier_warranty_returns.id"), nullable=False),
            sa.Column("quantity", sa.Numeric(14, 3), nullable=False),
            sa.Column("received_date", sa.Date(), nullable=False),
            sa.Column("notes", sa.Text(), nullable=False, server_default=""),
            sa.Column("created_by_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )
        op.create_index("ix_supplier_warranty_receipts_return_id", "supplier_warranty_receipts", ["return_id"])

    op.execute("CREATE SEQUENCE IF NOT EXISTS supplier_warranty_return_number_seq START 1")


def downgrade() -> None:
    existing = _tables()
    if "supplier_warranty_receipts" in existing:
        op.drop_table("supplier_warranty_receipts")
    if "supplier_warranty_returns" in existing:
        op.drop_table("supplier_warranty_returns")
    op.execute("DROP SEQUENCE IF EXISTS supplier_warranty_return_number_seq")
