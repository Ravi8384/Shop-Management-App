"""Supplier credit period and bill due dates.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-28

Fresh databases already get these columns from 0001 (it builds tables from the current models),
so each step checks first and only adds what is missing.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _columns(table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def _indexes(table: str) -> set[str]:
    return {i["name"] for i in sa.inspect(op.get_bind()).get_indexes(table)}


def upgrade() -> None:
    if "credit_days" not in _columns("suppliers"):
        op.add_column("suppliers", sa.Column("credit_days", sa.Integer(), nullable=False, server_default="30"))

    if "due_date" not in _columns("purchases"):
        op.add_column("purchases", sa.Column("due_date", sa.Date(), nullable=True))
    if "ix_purchases_due_date" not in _indexes("purchases"):
        op.create_index("ix_purchases_due_date", "purchases", ["due_date"])

    # Existing bills get a due date from their supplier's credit period (30 days by default).
    op.execute(
        "UPDATE purchases AS p SET due_date = p.purchase_date + s.credit_days "
        "FROM suppliers AS s WHERE s.id = p.supplier_id AND p.due_date IS NULL"
    )


def downgrade() -> None:
    if "ix_purchases_due_date" in _indexes("purchases"):
        op.drop_index("ix_purchases_due_date", table_name="purchases")
    if "due_date" in _columns("purchases"):
        op.drop_column("purchases", "due_date")
    if "credit_days" in _columns("suppliers"):
        op.drop_column("suppliers", "credit_days")
