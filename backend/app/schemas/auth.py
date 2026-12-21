"""NEXUS - Authentication and authorization schemas."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_validator,
)

from app.models.user import UserRole


class AuthBase(BaseModel):
    """Strict authentication request configuration."""

    model_config = ConfigDict(
        extra="forbid",
        hide_input_in_errors=True,
    )


class EmailBase(AuthBase):
    """Shared email validation."""

    email: EmailStr = Field(max_length=254)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.lower()

        if len(normalized) > 254:
            raise ValueError("Email exceeds maximum length.")

        return normalized


class UserRegister(EmailBase):
    """Public registration request."""

    full_name: str = Field(
        min_length=2,
        max_length=150,
    )

    password: SecretStr = Field(
        min_length=15,
        max_length=128,
    )

    @field_validator("full_name", mode="before")
    @classmethod
    def normalize_name(cls, value: object) -> object:
        if isinstance(value, str):
            return " ".join(value.split())

        return value

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: SecretStr) -> SecretStr:
        password = value.get_secret_value()

        if not password.strip():
            raise ValueError("Password cannot be blank.")

        if len(set(password)) == 1:
            raise ValueError("Repeated-character password rejected.")

        return value


class UserLogin(EmailBase):
    """User login request."""

    password: SecretStr = Field(
        min_length=1,
        max_length=128,
    )


class RefreshTokenRequest(AuthBase):
    """Access token renewal request."""

    refresh_token: SecretStr = Field(
        min_length=1,
        max_length=8192,
    )


class TokenResponse(BaseModel):
    """Successful authentication response."""

    access_token: str = Field(min_length=1)
    refresh_token: str = Field(min_length=1)
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(gt=0)


class TokenPayload(AuthBase):
    """Validated JWT claim structure."""

    sub: UUID
    jti: UUID
    iss: str = Field(min_length=1)
    aud: str = Field(min_length=1)
    iat: int
    exp: int
    token_type: Literal["access", "refresh"]
    token_version: int = Field(ge=0)


class UserResponse(BaseModel):
    """Public user profile without authentication secrets."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    full_name: str
    role: UserRole
    department: str | None = None
    is_active: bool
    is_verified: bool
    created_at: datetime
    updated_at: datetime


class LogoutResponse(BaseModel):
    """Logout confirmation."""

    message: str = "Successfully logged out."
