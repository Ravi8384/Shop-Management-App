"""Warranty period on products, and the invoice line each warranty came from.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-28

Fresh databases already get these columns from 0001 (it builds tables from the current models),
so each step checks first and only adds what is missing.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _columns(table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def _indexes(table: str) -> set[str]:
    return {i["name"] for i in sa.inspect(op.get_bind()).get_indexes(table)}


def upgrade() -> None:
    if "warranty_months" not in _columns("products"):
        op.add_column("products", sa.Column("warranty_months", sa.Integer(), nullable=False, server_default="0"))

    if "sale_item_id" not in _columns("warranties"):
        op.add_column("warranties", sa.Column("sale_item_id", sa.Uuid(), nullable=True))
        op.create_foreign_key("fk_warranties_sale_item_id", "warranties", "sale_items", ["sale_item_id"], ["id"])
    if "ix_warranties_sale_item_id" not in _indexes("warranties"):
        op.create_index("ix_warranties_sale_item_id", "warranties", ["sale_item_id"])


def downgrade() -> None:
    if "ix_warranties_sale_item_id" in _indexes("warranties"):
        op.drop_index("ix_warranties_sale_item_id", table_name="warranties")
    if "sale_item_id" in _columns("warranties"):
        op.drop_constraint("fk_warranties_sale_item_id", "warranties", type_="foreignkey")
        op.drop_column("warranties", "sale_item_id")
    if "warranty_months" in _columns("products"):
        op.drop_column("products", "warranty_months")
