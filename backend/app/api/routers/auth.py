import logging
import time

from fastapi import APIRouter, Depends, Request
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.permissions import Permission
from app.core.security import create_access_token
from app.db.session import get_db
from app.schemas.auth import ChangePasswordIn, LoginIn, ProfileIn, TokenOut, UserOut
from app.services import auth_service
from app.api.deps import CurrentUser, get_current_user
from app.models.auth import User

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger("app.auth")


def _user_out(user: User, role: str) -> dict:
    return {"id": str(user.id), "name": user.name, "email": user.email, "role": role, "is_active": user.is_active}


@router.post("/login")
def login(request: Request, body: LoginIn, db: Session = Depends(get_db)):
    started = time.perf_counter()
    client = request.client.host if request.client else "unknown"
    logger.info("POST /api/auth/login received from %s (email=%s)", client, body.email.lower())
    try:
        user = auth_service.authenticate(db, body.email, body.password)
        role = auth_service.role_of(db, user)
    except AppError as exc:
        logger.warning("POST /api/auth/login -> %s %s (%.0f ms)", exc.status_code, exc.message,
                       (time.perf_counter() - started) * 1000)
        raise
    except SQLAlchemyError:
        logger.exception("POST /api/auth/login -> 500 database error (%.0f ms). Check DATABASE_URL and that the "
                         "database is running and migrated.", (time.perf_counter() - started) * 1000)
        raise
    settings = get_settings()
    token = create_access_token(str(user.id), role)
    logger.info("POST /api/auth/login -> 200 for %s, role=%s, token expires in %d min (%.0f ms)",
                body.email.lower(), role, settings.access_token_expire_minutes,
                (time.perf_counter() - started) * 1000)
    return {
        **TokenOut(access_token=token, expires_in=settings.access_token_expire_minutes * 60).model_dump(),
        "user": _user_out(user, role),
    }


@router.post("/logout")
def logout():
    """Tokens are stateless. The app discards its token; the token then expires on its own."""
    return {"message": "You have been logged out."}


@router.get("/me")
def me(current: CurrentUser = Depends(get_current_user)):
    return _user_out(current.model, current.role)


@router.put("/me")
def update_me(body: ProfileIn, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    user = auth_service.update_profile(db, current.model, body)
    return _user_out(user, current.role)


@router.post("/change-password")
def change_password(body: ChangePasswordIn, current: CurrentUser = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    auth_service.change_password(db, current.model, body)
    return {"message": "Your password has been changed."}
