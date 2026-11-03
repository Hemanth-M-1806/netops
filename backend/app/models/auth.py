"""Authentication and User Pydantic models."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserRole(str, Enum):
    ADMIN = "admin"
    OPERATOR = "operator"
    VIEWER = "viewer"


class UserRegisterIn(BaseModel):
    username: str = Field(
        ...,
        min_length=3,
        max_length=64,
        pattern=r"^[a-zA-Z0-9_\-\.]+$",
        description="Alphanumeric username with underscores, dashes, or dots",
    )
    email: EmailStr = Field(..., description="Valid corporate email address")
    password: str = Field(
        ...,
        min_length=8,
        max_length=128,
        description="Plaintext password to be validated and hashed via Argon2",
    )
    full_name: str | None = Field(default=None, max_length=128)
    role: UserRole = Field(default=UserRole.OPERATOR)


class UserLoginIn(BaseModel):
    username_or_email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    full_name: str | None = None
    role: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut
