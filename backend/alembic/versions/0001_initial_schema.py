"""Initial schema: all tables, document-number sequences, and reference data.

Revision ID: 0001
Revises:
Create Date: 2026-12-28
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.db.base import Base
from app.db.sequences import ALL_SEQUENCES
import app.models  # noqa: F401  registers all tables on Base.metadata

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ROLES = ["admin", "manager", "cashier"]
EXPENSE_CATEGORIES = [
    "Rent", "Electricity", "Salary", "Transportation", "Maintenance", "Internet", "Miscellaneous",
]
DEFAULT_SETTINGS = {
    "shop_name": "Electrical Shop",
    "owner_name": "",
    "phone": "",
    "email": "",
    "address": "",
    "gstin": "",
    "logo_url": "",
    "invoice_prefix": "INV",
    "purchase_prefix": "PUR",
    "invoice_footer": "Thank you for your business.",
    "terms_and_conditions": "Goods once sold will not be taken back.",
    "default_gst_percent": "18",
    "default_min_stock": "5",
    "default_unit": "piece",
    "default_pricing_mode": "exclusive",
    "credit_days": "30",
    "allow_negative_stock": "false",  # fixed off in the basic version
}


def upgrade() -> None:
    bind = op.get_bind()
    for seq in ALL_SEQUENCES:
        seq.create(bind, checkfirst=True)
    Base.metadata.create_all(bind=bind)

    roles = sa.table("roles", sa.column("id", sa.Integer), sa.column("name", sa.String))
    op.bulk_insert(roles, [{"id": i + 1, "name": name} for i, name in enumerate(ROLES)])

    categories = sa.table("expense_categories", sa.column("id", sa.Integer), sa.column("name", sa.String))
    op.bulk_insert(categories, [{"id": i + 1, "name": name} for i, name in enumerate(EXPENSE_CATEGORIES)])

    settings = sa.table("shop_settings", sa.column("key", sa.String), sa.column("value", sa.Text))
    op.bulk_insert(settings, [{"key": k, "value": v} for k, v in DEFAULT_SETTINGS.items()])


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
    for seq in ALL_SEQUENCES:
        seq.drop(bind, checkfirst=True)
