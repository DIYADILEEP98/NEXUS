"""NEXUS - JWT security tests."""

import secrets
import time
from uuid import uuid4

import jwt
import pytest

from app.core.tokens import (
    TokenError,
    TokenExpiredError,
    TokenRevokedError,
    TokenService,
    TokenSettings,
)


@pytest.fixture
def service():
    return TokenService(
        TokenSettings(
            JWT_SECRET_KEY=secrets.token_hex(64),
            JWT_ACCESS_TOKEN_EXPIRE_MINUTES=15,
            JWT_REFRESH_TOKEN_EXPIRE_DAYS=7,
            JWT_ISSUER="nexus-api",
            JWT_AUDIENCE="nexus-client",
        )
    )


@pytest.fixture
def user_id():
    return uuid4()


@pytest.fixture
def payload(user_id):
    now = int(time.time())

    return {
        "sub": str(user_id),
        "jti": str(uuid4()),
        "iss": "nexus-api",
        "aud": "nexus-client",
        "iat": now,
        "exp": now + 900,
        "token_type": "access",
        "token_version": 0,
    }


def sign(service, payload):
    return jwt.encode(
        payload,
        service.settings.JWT_SECRET_KEY.get_secret_value(),
        algorithm="HS256",
    )


def test_access_token(service, user_id):
    token = service.create_access_token(user_id, 0)
    claims = service.verify_token(token, "access", 0)

    assert claims.sub == user_id
    assert claims.token_type == "access"
    assert claims.exp - claims.iat == 900


def test_refresh_token(service, user_id):
    token = service.create_refresh_token(user_id, 0)
    claims = service.verify_token(token, "refresh", 0)

    assert claims.sub == user_id
    assert claims.token_type == "refresh"
    assert claims.exp - claims.iat == 604800


def test_token_pair(service, user_id):
    pair = service.create_token_pair(user_id, 0)

    assert pair.access_token != pair.refresh_token
    assert pair.token_type == "bearer"
    assert pair.expires_in == 900


def test_unique_token_identifiers(service, user_id):
    first = service.create_access_token(user_id, 0)
    second = service.create_access_token(user_id, 0)

    assert first != second

    assert (
        service.decode_token(first, "access").jti
        != service.decode_token(second, "access").jti
    )


def test_expired_token(service, payload):
    payload["iat"] -= 1000
    payload["exp"] -= 1000

    with pytest.raises(TokenExpiredError):
        service.decode_token(sign(service, payload), "access")


def test_invalid_signature(service, payload):
    token = jwt.encode(
        payload,
        secrets.token_hex(64),
        algorithm="HS256",
    )

    with pytest.raises(TokenError):
        service.decode_token(token, "access")


def test_refresh_as_access(service, user_id):
    token = service.create_refresh_token(user_id, 0)

    with pytest.raises(TokenError):
        service.decode_token(token, "access")


def test_access_as_refresh(service, user_id):
    token = service.create_access_token(user_id, 0)

    with pytest.raises(TokenError):
        service.decode_token(token, "refresh")


@pytest.mark.parametrize("kind", ["access", "refresh"])
def test_revoked_token(service, user_id, kind):
    token = service._create_token(user_id, 0, kind)

    with pytest.raises(TokenRevokedError):
        service.verify_token(token, kind, 1)


@pytest.mark.parametrize(
    "claim",
    [
        "sub",
        "jti",
        "iss",
        "aud",
        "iat",
        "exp",
        "token_type",
        "token_version",
    ],
)
def test_missing_claim(service, payload, claim):
    del payload[claim]

    with pytest.raises(TokenError):
        service.decode_token(sign(service, payload), "access")


@pytest.mark.parametrize(
    ("claim", "value"),
    [
        ("iss", "unknown-issuer"),
        ("aud", "unknown-audience"),
        ("sub", "invalid-uuid"),
        ("jti", "invalid-uuid"),
        ("token_type", "admin"),
        ("token_version", -1),
        ("token_version", True),
        ("token_version", "0"),
        ("role", "admin"),
    ],
)
def test_invalid_claim(service, payload, claim, value):
    payload[claim] = value

    with pytest.raises(TokenError):
        service.decode_token(sign(service, payload), "access")


@pytest.mark.parametrize(
    "token",
    ["", "invalid", "a.b.c", "x" * 8193, None],
)
def test_malformed_token(service, token):
    with pytest.raises(TokenError):
        service.decode_token(token, "access")


def test_future_issue_time(service, payload):
    payload["iat"] = int(time.time()) + 3600
    payload["exp"] = payload["iat"] + 900

    with pytest.raises(TokenError):
        service.decode_token(sign(service, payload), "access")


def test_excessive_lifetime(service, payload):
    payload["exp"] = payload["iat"] + 86400

    with pytest.raises(TokenError):
        service.decode_token(sign(service, payload), "access")


def test_invalid_algorithm(service, payload):
    token = jwt.encode(
        payload,
        secrets.token_hex(64),
        algorithm="HS512",
    )

    with pytest.raises(TokenError):
        service.decode_token(token, "access")


def test_unsigned_token(service, payload):
    token = jwt.encode(
        payload,
        key="",
        algorithm="none",
    )

    with pytest.raises(TokenError):
        service.decode_token(token, "access")


def test_negative_token_version(service, user_id):
    with pytest.raises(ValueError):
        service.create_access_token(user_id, -1)


def test_invalid_user_id(service):
    with pytest.raises(ValueError):
        service.create_access_token("invalid", 0)


def test_invalid_token_type(service, user_id):
    with pytest.raises(ValueError):
        service._create_token(user_id, 0, "invalid")


def test_secret_masking(service):
    secret = service.settings.JWT_SECRET_KEY.get_secret_value()

    assert secret not in repr(service.settings)
    assert secret not in service.settings.model_dump_json()
