"""NEXUS - Password security tests."""

import hashlib

import pytest

from app.core.passwords import (
    PasswordPolicyError,
    PasswordService,
)


@pytest.fixture(scope="module")
def service():
    return PasswordService()


@pytest.fixture(scope="module")
def password():
    return "Enterprise-Test-Passphrase-2026"


@pytest.fixture(scope="module")
def password_hash(service, password):
    return service.hash_password(password)


def test_argon2id(password_hash):
    assert password_hash.startswith("$argon2id$")


def test_password_not_plaintext(password, password_hash):
    assert password not in password_hash


def test_valid_password(service, password, password_hash):
    assert service.verify_password(password, password_hash)


def test_wrong_password(service, password_hash):
    assert not service.verify_password(
        "Incorrect-Test-Password",
        password_hash,
    )


def test_unique_salts(service, password):
    first = service.hash_password(password)
    second = service.hash_password(password)

    assert first != second


@pytest.mark.parametrize(
    "value",
    [
        "",
        "short",
        "A" * 14,
        "A" * 15,
        " " * 25,
        "x" * 129,
        "password123456789",
        "PASSWORD123456789",
        "123456789012345",
        "qwertyuiop123456",
        "administrator123",
        "nexuspassword123",
        "passwordpassword",
    ],
)
def test_rejected_passwords(service, value):
    with pytest.raises(PasswordPolicyError):
        service.hash_password(value)


def test_invalid_password_type(service):
    with pytest.raises(PasswordPolicyError):
        service.validate_password(12345)


def test_empty_password(service, password_hash):
    assert not service.verify_password("", password_hash)


def test_empty_hash(service, password):
    assert not service.verify_password(password, "")


def test_unknown_hash(service, password):
    assert not service.verify_password(password, "invalid-hash")


def test_oversized_password(service, password_hash):
    assert not service.verify_password(
        "x" * 129,
        password_hash,
    )


def test_verify_and_update(service, password, password_hash):
    valid, replacement = service.verify_and_update(
        password,
        password_hash,
    )

    assert valid is True
    assert replacement is None


def test_invalid_update(service, password_hash):
    valid, replacement = service.verify_and_update(
        "Incorrect-Password",
        password_hash,
    )

    assert valid is False
    assert replacement is None


def test_empty_update(service):
    assert service.verify_and_update("", "") == (False, None)


def test_unknown_update(service, password):
    assert service.verify_and_update(
        password,
        "invalid-hash",
    ) == (False, None)


def test_oversized_update(service, password_hash):
    assert service.verify_and_update(
        "x" * 129,
        password_hash,
    ) == (False, None)


def test_password_spaces_preserved(service):
    value = "  Enterprise security example  "

    hashed = service.hash_password(value)

    assert service.verify_password(value, hashed)
    assert not service.verify_password(value.strip(), hashed)


def test_unicode_normalization(service):
    composed = "Enterprise-Caf\u00e9-Example"
    decomposed = "Enterprise-Cafe\u0301-Example"

    hashed = service.hash_password(composed)

    assert service.verify_password(decomposed, hashed)


def test_generated_password(service):
    generated = service.generate_password()

    assert len(generated) >= 32
    assert service.validate_password(generated) == generated


def test_generated_password_unique(service):
    values = {service.generate_password() for _ in range(100)}

    assert len(values) == 100


def test_offline_blocklist(tmp_path):
    password = "Compromised-Example-Password"

    digest = hashlib.sha256(password.encode()).hexdigest()

    path = tmp_path / "blocked.txt"
    path.write_text(digest + "\n\n", encoding="utf-8")

    service = PasswordService(path)

    with pytest.raises(PasswordPolicyError):
        service.hash_password(password)


def test_invalid_blocklist(tmp_path):
    path = tmp_path / "invalid.txt"
    path.write_text("invalid-digest", encoding="utf-8")

    with pytest.raises(ValueError):
        PasswordService(path)


def test_missing_blocklist(tmp_path):
    with pytest.raises(FileNotFoundError):
        PasswordService(tmp_path / "missing.txt")


def test_maximum_length(service):
    password = "Ab" * 64

    assert service.validate_password(password) == password


def test_minimum_length(service):
    password = "ExampleSecure15"

    assert service.validate_password(password) == password
