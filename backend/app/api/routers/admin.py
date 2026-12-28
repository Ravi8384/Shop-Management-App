"""Users and roles, shop settings, and the audit log."""
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_current_user, require
from app.api.serializers import page_out
from app.core.errors import NotFoundError
from app.core.permissions import Permission
from app.db.session import get_db
from app.models.auth import User
from app.schemas.auth import UserCreateIn, UserUpdateIn
from app.schemas.operations import ShopSettingsIn
from app.services import auth_service, settings_service
from app.services.common import get_settings
from app.models.auth import AuditLog
from app.api.serializers import plain

router = APIRouter(tags=["admin"])


def _user_row(user: User, role: str) -> dict:
    return {"id": str(user.id), "name": user.name, "email": user.email, "role": role,
            "is_active": user.is_active, "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None}


@router.get("/users")
def list_users(page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=100),
               _: CurrentUser = Depends(require(Permission.MANAGE_SETTINGS)), db: Session = Depends(get_db)):
    rows, total = auth_service.list_users(db, page, page_size)
    return page_out(rows, total, page, page_size, lambda r: _user_row(r[0], r[1]))


@router.post("/users", status_code=201)
def create_user(body: UserCreateIn, current: CurrentUser = Depends(require(Permission.MANAGE_SETTINGS)),
                db: Session = Depends(get_db)):
    user = auth_service.create_user(db, body, current.id)
    return _user_row(user, body.role)


@router.put("/users/{user_id}")
def update_user(user_id: UUID, body: UserUpdateIn, current: CurrentUser = Depends(require(Permission.MANAGE_SETTINGS)),
                db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("User")
    user = auth_service.update_user(db, user, body, current.id)
    return _user_row(user, auth_service.role_of(db, user))


@router.get("/settings")
def get_shop_settings(_: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    values = get_settings(db)
    return {k: v for k, v in values.items()}


@router.put("/settings")
def save_shop_settings(body: ShopSettingsIn, current: CurrentUser = Depends(require(Permission.MANAGE_SETTINGS)),
                       db: Session = Depends(get_db)):
    return settings_service.save_settings(db, body, current.id)


@router.get("/audit-logs")
def audit_logs(entity: str | None = None, user_id: UUID | None = None,
               page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=100),
               _: CurrentUser = Depends(require(Permission.MANAGE_SETTINGS)), db: Session = Depends(get_db)):
    rows, total = auth_service.list_audit_logs(db, entity=entity, user_id=user_id, page=page, page_size=page_size)
    def row(r):
        entry = {c.key: plain(getattr(r[0], c.key)) for c in AuditLog.__table__.columns}
        entry["user_name"] = r[1]
        return entry
    return page_out(rows, total, page, page_size, row)
