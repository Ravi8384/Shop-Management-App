from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints

from app.schemas.common import ORMModel

Email = Annotated[str, StringConstraints(strip_whitespace=True, max_length=255,
                                         pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
Password = Annotated[str, Field(min_length=8, max_length=128)]
Role = Literal["admin", "manager", "cashier"]


class LoginIn(BaseModel):
    email: Email
    password: str = Field(min_length=1, max_length=128)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class UserOut(ORMModel):
    id: UUID
    name: str
    email: str
    role: str
    is_active: bool


class ChangePasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: Password


class ProfileIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: Email


class UserCreateIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: Email
    password: Password
    role: Role


class UserUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    role: Role | None = None
    is_active: bool | None = None
    password: Password | None = None
