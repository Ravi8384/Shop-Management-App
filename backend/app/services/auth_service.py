import logging
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, NotFoundError
from app.core.security import hash_password, verify_password
from app.models.auth import AuditLog, Role, User
from app.schemas.auth import ChangePasswordIn, ProfileIn, UserCreateIn, UserUpdateIn
from app.services.common import audit, paginate, utcnow

logger = logging.getLogger("app.auth")

INVALID_LOGIN = "Email or password is incorrect."


def authenticate(db: Session, email: str, password: str) -> User:
    # The password itself is never logged, only the outcome and the reason for it.
    normalized = email.lower()
    logger.info("Login step 1/4: looking up user %s", normalized)
    user = db.execute(select(User).where(User.email == normalized)).scalar_one_or_none()
    if user is None:
        logger.warning("Login FAILED for %s: no user with this email in the database (401)", normalized)
        raise AppError(INVALID_LOGIN, 401)

    logger.info("Login step 2/4: user found (id=%s, active=%s)", user.id, user.is_active)
    if not user.password_hash.startswith("pbkdf2_sha256$"):
        logger.error("Login FAILED for %s: stored password hash has an unknown format, so no password can match (401)",
                     normalized)
        raise AppError(INVALID_LOGIN, 401)

    logger.info("Login step 3/4: checking password")
    if not verify_password(password, user.password_hash):
        logger.warning("Login FAILED for %s: password does not match the stored one (401)", normalized)
        raise AppError(INVALID_LOGIN, 401)

    if not user.is_active:
        logger.warning("Login FAILED for %s: account is disabled (403)", normalized)
        raise AppError("This account is disabled. Ask the admin to enable it.", 403)
    user.last_login_at = utcnow()
    db.commit()
    logger.info("Login step 4/4: password OK, last_login_at updated for %s", normalized)
    return user


def role_of(db: Session, user: User) -> str:
    return db.execute(select(Role.name).where(Role.id == user.role_id)).scalar_one()


def get_role_id(db: Session, name: str) -> int:
    role_id = db.execute(select(Role.id).where(Role.name == name)).scalar_one_or_none()
    if role_id is None:
        raise AppError("Unknown role.", 400, {"role": "Choose a valid role."})
    return role_id


def _ensure_email_free(db: Session, email: str, exclude: UUID | None = None) -> None:
    stmt = select(User.id).where(User.email == email.lower())
    if exclude is not None:
        stmt = stmt.where(User.id != exclude)
    if db.execute(stmt.limit(1)).first() is not None:
        raise AppError("Another user already uses this email.", 409, {"email": "Already in use."})


def _ensure_not_last_admin(db: Session, user: User, new_role: str | None = None, deactivating: bool = False) -> None:
    current = role_of(db, user)
    loses_admin = current == "admin" and (new_role not in (None, "admin") or deactivating)
    if not loses_admin:
        return
    remaining = db.execute(
        select(User.id).join(Role, Role.id == User.role_id)
        .where(Role.name == "admin", User.is_active.is_(True), User.id != user.id).limit(1)
    ).first()
    if remaining is None:
        raise AppError("There must always be at least one active admin.", 400)


def create_user(db: Session, data: UserCreateIn, actor_id: UUID | None) -> User:
    _ensure_email_free(db, data.email)
    user = User(name=data.name, email=data.email.lower(), password_hash=hash_password(data.password),
                role_id=get_role_id(db, data.role), is_active=True)
    db.add(user)
    db.flush()
    audit(db, actor_id, "create", "user", user.id, {"email": user.email, "role": data.role})
    db.commit()
    return user


def update_user(db: Session, user: User, data: UserUpdateIn, actor_id: UUID | None) -> User:
    if data.role is not None:
        _ensure_not_last_admin(db, user, new_role=data.role)
    if data.is_active is False:
        _ensure_not_last_admin(db, user, deactivating=True)
    if data.name is not None:
        user.name = data.name
    if data.role is not None:
        user.role_id = get_role_id(db, data.role)
    if data.is_active is not None:
        user.is_active = data.is_active
    if data.password is not None:
        user.password_hash = hash_password(data.password)
    audit(db, actor_id, "update", "user", user.id,
          {"role": data.role, "is_active": data.is_active, "password_changed": data.password is not None})
    db.commit()
    return user


def list_users(db: Session, page=1, page_size=50):
    stmt = select(User, Role.name).join(Role, Role.id == User.role_id).order_by(User.name)
    return paginate(db, stmt, page, page_size)


def update_profile(db: Session, user: User, data: ProfileIn) -> User:
    _ensure_email_free(db, data.email, exclude=user.id)
    user.name = data.name
    user.email = data.email.lower()
    audit(db, user.id, "update", "profile", user.id, {"email": user.email})
    db.commit()
    return user


def change_password(db: Session, user: User, data: ChangePasswordIn) -> None:
    if not verify_password(data.current_password, user.password_hash):
        raise AppError("Your current password is incorrect.", 400, {"current_password": "Incorrect."})
    user.password_hash = hash_password(data.new_password)
    audit(db, user.id, "password_change", "user", user.id)
    db.commit()


def list_audit_logs(db: Session, *, entity=None, user_id=None, date_from: datetime | None = None,
                    page=1, page_size=50):
    stmt = select(AuditLog, User.name).outerjoin(User, User.id == AuditLog.user_id) \
        .order_by(AuditLog.created_at.desc())
    if entity:
        stmt = stmt.where(AuditLog.entity == entity)
    if user_id:
        stmt = stmt.where(AuditLog.user_id == user_id)
    if date_from:
        stmt = stmt.where(AuditLog.created_at >= date_from)
    return paginate(db, stmt, page, page_size)
