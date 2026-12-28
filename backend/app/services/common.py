import json
from datetime import UTC, date, datetime, time
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError, NotFoundError
from app.models.auth import AuditLog, ShopSetting

SETTING_DEFAULTS: dict[str, str] = {
    "shop_name": "Electrical Shop", "owner_name": "", "phone": "", "email": "", "address": "",
    "gstin": "", "logo_url": "", "invoice_prefix": "INV", "purchase_prefix": "PUR",
    "invoice_footer": "Thank you for your business.",
    "terms_and_conditions": "Goods once sold will not be taken back.",
    "default_gst_percent": "18", "default_min_stock": "5", "default_unit": "piece",
    "default_pricing_mode": "exclusive", "credit_days": "30", "allow_negative_stock": "false",
}


def utcnow() -> datetime:
    return datetime.now(UTC)


def start_of_day(d: date) -> datetime:
    return datetime.combine(d, time.min, tzinfo=UTC)


def end_of_day(d: date) -> datetime:
    return datetime.combine(d, time.max, tzinfo=UTC)


def dec(value) -> Decimal:
    return Decimal(str(value if value is not None else 0))


def audit(db: Session, user_id: UUID | None, action: str, entity: str, entity_id, details: dict | None = None) -> None:
    db.add(AuditLog(
        user_id=user_id, action=action, entity=entity, entity_id=str(entity_id),
        details=json.dumps(details or {}, default=str), created_at=utcnow(),
    ))


def get_settings(db: Session) -> dict[str, str]:
    values = dict(SETTING_DEFAULTS)
    for row in db.execute(select(ShopSetting)).scalars():
        values[row.key] = row.value
    return values


def get_or_404(db: Session, model, id_value, what: str):
    obj = db.get(model, id_value)
    if obj is None:
        raise NotFoundError(what)
    return obj


def paginate(db: Session, stmt: Select, page: int, page_size: int) -> tuple[list, int]:
    """Runs a page of rows. Returns (rows, total). Rows are SQLAlchemy Row objects."""
    total = db.execute(select(func.count()).select_from(stmt.order_by(None).subquery())).scalar_one()
    rows = db.execute(stmt.limit(page_size).offset((page - 1) * page_size)).all()
    return rows, total


def ordered(stmt: Select, sort_map: dict, sort: str | None, order: str | None, default):
    column = sort_map.get(sort or "", default)
    direction = column.desc() if (order or "asc").lower() == "desc" else column.asc()
    return stmt.order_by(direction)


def ensure_unique(db: Session, model, column, value, message: str, exclude_id=None, field: str | None = None) -> None:
    stmt = select(model.id).where(column == value)
    if exclude_id is not None:
        stmt = stmt.where(model.id != exclude_id)
    if db.execute(stmt.limit(1)).first() is not None:
        raise AppError(message, 409, {field: message} if field else {})


def ensure_active(obj, what: str) -> None:
    if not getattr(obj, "is_active", True):
        raise AppError(f"{what} is inactive. Reactivate it before using it.")


def add_months(d: date, months: int) -> date:
    month_index = d.month - 1 + months
    year = d.year + month_index // 12
    month = month_index % 12 + 1
    import calendar
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)
