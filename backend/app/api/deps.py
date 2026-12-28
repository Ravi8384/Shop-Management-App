from dataclasses import dataclass
from uuid import UUID

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.permissions import Permission, has_permission
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.auth import Role, User

_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class CurrentUser:
    id: UUID
    name: str
    email: str
    role: str
    model: User


def get_current_user(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
                     db: Session = Depends(get_db)) -> CurrentUser:
    if credentials is None:
        raise AppError("Please log in to continue.", 401)
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError as exc:
        raise AppError("Your session has expired. Please log in again.", 401) from exc
    except jwt.PyJWTError as exc:
        raise AppError("Please log in to continue.", 401) from exc
    try:
        user_id = UUID(payload["sub"])
    except (KeyError, ValueError) as exc:
        raise AppError("Please log in to continue.", 401) from exc
    row = db.get(User, user_id)
    if row is None or not row.is_active:
        raise AppError("Please log in to continue.", 401)
    role = db.query(Role.name).filter(Role.id == row.role_id).scalar()
    return CurrentUser(id=row.id, name=row.name, email=row.email, role=role, model=row)


def require(permission: Permission):
    """Dependency factory: the endpoint runs only if the user's role grants the permission."""
    def checker(current: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if not has_permission(current.role, permission):
            raise AppError("You do not have permission to do this.", 403)
        return current
    return checker


def is_admin(current: CurrentUser) -> bool:
    return current.role == "admin"
