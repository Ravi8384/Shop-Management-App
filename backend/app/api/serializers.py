"""Turns ORM objects into JSON-safe dicts. Money and quantities are sent as strings so no precision is lost."""
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID


from typing import Any


def plain(value) -> Any:
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    return value


def model_dict(obj, **extra) -> dict:
    data = {c.key: getattr(obj, c.key) for c in obj.__table__.columns}
    data.update(extra)
    return plain(data)


def page_out(rows: list, total: int, page: int, page_size: int, mapper=lambda r: r) -> dict:
    return {"items": [plain(mapper(r)) for r in rows], "total": total, "page": page, "page_size": page_size}
