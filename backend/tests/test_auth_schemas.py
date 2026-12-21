"""NEXUS - Authentication schema tests."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.models.user import UserRole
from app.schemas.auth import (
    LogoutResponse,
    RefreshTokenRequest,
    TokenPayload,
    TokenResponse,
    UserLogin,
    UserRegister,
    UserResponse,
)


@pytest.fixture
def registration():
    return {
        "email": "analyst@example.com",
        "full_name": "Finance Analyst",
        "password": "Example-Test-Passphrase-2026",
    }


def test_valid_registration(registration):
    user = UserRegister(**registration)

    assert user.email == "analyst@example.com"
    assert user.full_name == "Finance Analyst"


def test_email_normalization(registration):
    registration["email"] = "ANALYST@EXAMPLE.COM"

    user = UserRegister(**registration)

    assert user.email == "analyst@example.com"


def test_name_normalization(registration):
    registration["full_name"] = "  Finance   Analyst  "

    user = UserRegister(**registration)

    assert user.full_name == "Finance Analyst"


@pytest.mark.parametrize(
    "email",
    [
        "",
        "invalid",
        "user@",
        "@example.com",
        "user example.com",
    ],
)
def test_invalid_email(registration, email):
    registration["email"] = email

    with pytest.raises(ValidationError):
        UserRegister(**registration)


@pytest.mark.parametrize(
    "password",
    [
        "",
        "short",
        "12345678901234",
        " " * 20,
        "A" * 20,
        "x" * 129,
    ],
)
def test_invalid_password(registration, password):
    registration["password"] = password

    with pytest.raises(ValidationError):
        UserRegister(**registration)


@pytest.mark.parametrize(
    "name",
    ["", " ", "A", "X" * 151],
)
def test_invalid_name(registration, name):
    registration["full_name"] = name

    with pytest.raises(ValidationError):
        UserRegister(**registration)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("role", "admin"),
        ("is_active", True),
        ("is_verified", True),
        ("department", "Finance"),
        ("token_version", 10),
        ("password_hash", "fake"),
        ("failed_login_attempts", 0),
    ],
)
def test_registration_privilege_injection(
    registration,
    field,
    value,
):
    registration[field] = value

    with pytest.raises(ValidationError):
        UserRegister(**registration)


def test_password_masking(registration):
    user = UserRegister(**registration)

    assert registration["password"] not in repr(user)
    assert registration["password"] not in user.model_dump_json()


def test_password_spaces_preserved(registration):
    password = "  example long passphrase  "
    registration["password"] = password

    user = UserRegister(**registration)

    assert user.password.get_secret_value() == password


def test_valid_login():
    login = UserLogin(
        email="user@example.com",
        password="Example-Test-Passphrase",
    )

    assert login.email == "user@example.com"


def test_empty_login_password():
    with pytest.raises(ValidationError):
        UserLogin(
            email="user@example.com",
            password="",
        )


def test_refresh_token():
    request = RefreshTokenRequest(
        refresh_token="example-refresh-token",
    )

    assert "example-refresh-token" not in repr(request)


def test_empty_refresh_token():
    with pytest.raises(ValidationError):
        RefreshTokenRequest(refresh_token="")


def test_token_response():
    response = TokenResponse(
        access_token="example-access",
        refresh_token="example-refresh",
        expires_in=900,
    )

    assert response.token_type == "bearer"
    assert response.expires_in == 900


def test_invalid_token_expiry():
    with pytest.raises(ValidationError):
        TokenResponse(
            access_token="example-access",
            refresh_token="example-refresh",
            expires_in=0,
        )


def test_token_payload():
    payload = TokenPayload(
        sub=uuid4(),
        jti=uuid4(),
        iss="nexus-api",
        aud="nexus-client",
        iat=1000,
        exp=1900,
        token_type="access",
        token_version=0,
    )

    assert payload.token_type == "access"


def test_safe_user_response():
    now = datetime.now(UTC)

    user = UserResponse(
        id=uuid4(),
        email="user@example.com",
        full_name="Example User",
        role=UserRole.VIEWER,
        is_active=True,
        is_verified=False,
        created_at=now,
        updated_at=now,
    )

    data = user.model_dump()

    assert "password_hash" not in data
    assert "password" not in data
    assert "token_version" not in data
    assert "failed_login_attempts" not in data


def test_logout_response():
    response = LogoutResponse()

    assert response.message == "Successfully logged out."
