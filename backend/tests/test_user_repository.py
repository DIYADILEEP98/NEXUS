"""NEXUS - User repository integration tests."""

from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from uuid import uuid4

import pytest
from sqlalchemy import event

from app.core.passwords import password_service
from app.models.user import UserRole
from app.repositories.user import (
    DuplicateUserError,
    UserRepository,
)


@pytest.fixture
def repo(db_session):
    return UserRepository(db_session)


@pytest.fixture(scope="module")
def password_hash():
    return password_service.hash_password("Enterprise-Repository-Test-2026")


@pytest.fixture
def user(repo, password_hash):
    return repo.create(
        email=f"test-{uuid4().hex}@example.com",
        full_name="Repository Test User",
        password_hash=password_hash,
    )


def test_create_user(user):
    assert user.id is not None
    assert user.full_name == "Repository Test User"


def test_default_role(user):
    assert user.role == UserRole.VIEWER


def test_default_account_status(user):
    assert user.is_active is True
    assert user.is_verified is False


def test_default_security_values(user):
    assert user.failed_login_attempts == 0
    assert user.token_version == 0
    assert user.locked_until is None
    assert user.last_login_at is None


def test_user_timestamps(user):
    assert user.created_at is not None
    assert user.updated_at is not None
    assert user.password_changed_at is not None


def test_get_by_id(repo, user):
    result = repo.get_by_id(user.id)

    assert result is not None
    assert result.id == user.id


def test_missing_user_id(repo):
    assert repo.get_by_id(uuid4()) is None


def test_get_by_email(repo, user):
    result = repo.get_by_email(user.email)

    assert result is not None
    assert result.id == user.id


def test_case_insensitive_email(repo, user):
    result = repo.get_by_email(user.email.upper())

    assert result is not None
    assert result.id == user.id


def test_email_whitespace(repo, user):
    result = repo.get_by_email(f"  {user.email}  ")

    assert result is not None
    assert result.id == user.id


def test_missing_email(repo):
    email = f"missing-{uuid4().hex}@example.com"

    assert repo.get_by_email(email) is None


def test_email_exists(repo, user):
    assert repo.email_exists(user.email)


def test_email_does_not_exist(repo):
    email = f"missing-{uuid4().hex}@example.com"

    assert not repo.email_exists(email)


def test_duplicate_email(repo, user, password_hash):
    with pytest.raises(DuplicateUserError):
        repo.create(
            email=user.email,
            full_name="Duplicate User",
            password_hash=password_hash,
        )


def test_duplicate_uppercase_email(repo, user, password_hash):
    with pytest.raises(DuplicateUserError):
        repo.create(
            email=user.email.upper(),
            full_name="Duplicate User",
            password_hash=password_hash,
        )


def test_plaintext_password_rejected(repo):
    with pytest.raises(ValueError):
        repo.create(
            email=f"test-{uuid4().hex}@example.com",
            full_name="Invalid User",
            password_hash="plaintext-password",
        )


def test_authentication_lookup(repo, user, password_hash):
    result = repo.get_for_authentication(user.email)

    assert result is not None
    assert result.password_hash == password_hash


def test_missing_authentication_user(repo):
    email = f"missing-{uuid4().hex}@example.com"

    assert repo.get_for_authentication(email) is None


def test_password_verification(repo, user):
    result = repo.get_for_authentication(user.email)

    assert password_service.verify_password(
        "Enterprise-Repository-Test-2026",
        result.password_hash,
    )


def test_initial_account_unlocked(repo, user):
    assert not repo.is_locked(user)


@pytest.mark.parametrize("attempts", [1, 2, 3, 4])
def test_failed_login_counter(repo, user, attempts):
    for _ in range(attempts):
        result = repo.record_failed_login(user.id)

    assert result.failed_login_attempts == attempts
    assert not repo.is_locked(result)


def test_account_lockout(repo, user):
    for _ in range(5):
        result = repo.record_failed_login(user.id)

    assert result.failed_login_attempts == 5
    assert repo.is_locked(result)
    assert result.locked_until is not None


def test_lockout_duration(repo, user):
    for _ in range(5):
        result = repo.record_failed_login(user.id)

    remaining = (result.locked_until - datetime.now(UTC)).total_seconds()

    assert 840 < remaining <= 900


def test_locked_account_counter(repo, user):
    for _ in range(10):
        result = repo.record_failed_login(user.id)

    assert result.failed_login_attempts == 5


def test_lockout_not_extended(repo, user):
    for _ in range(5):
        result = repo.record_failed_login(user.id)

    original_lock = result.locked_until

    result = repo.record_failed_login(user.id)

    assert result.locked_until == original_lock


def test_expired_lockout_recovery(repo, user, db_session):
    user.failed_login_attempts = 5
    user.locked_until = datetime.now(UTC) - timedelta(minutes=1)

    db_session.flush()

    assert not repo.is_locked(user)

    result = repo.record_failed_login(user.id)

    assert result.failed_login_attempts == 1
    assert result.locked_until is None


def test_unverified_login_blocked(repo, user):
    with pytest.raises(PermissionError):
        repo.record_successful_login(user.id, 0)


def test_successful_login_logic(repo, user):
    with patch.object(repo, "get_for_update", return_value=user):
        user.is_verified = True
        user.failed_login_attempts = 3

        with patch.object(repo.db, "flush"):
            result = repo.record_successful_login(user.id, 0)

        assert result.failed_login_attempts == 0
        assert result.last_login_at is not None
        assert result.locked_until is None

    repo.db.expire(user)


def test_inactive_login_blocked(repo, user):
    with patch.object(repo, "get_for_update", return_value=user):
        user.is_verified = True
        user.is_active = False

        with pytest.raises(PermissionError):
            repo.record_successful_login(user.id, 0)

    repo.db.expire(user)


def test_locked_login_blocked(repo, user):
    with patch.object(repo, "get_for_update", return_value=user):
        user.is_verified = True
        user.locked_until = datetime.now(UTC) + timedelta(minutes=10)

        with pytest.raises(PermissionError):
            repo.record_successful_login(user.id, 0)

    repo.db.expire(user)


def test_stale_token_version_blocked(repo, user):
    with patch.object(repo, "get_for_update", return_value=user):
        user.is_verified = True
        user.token_version = 2

        with pytest.raises(PermissionError):
            repo.record_successful_login(user.id, 1)

    repo.db.expire(user)


def test_revoke_tokens(repo, user):
    result = repo.revoke_all_tokens(user.id)

    assert result.token_version == 1


def test_multiple_revocations(repo, user):
    for _ in range(5):
        result = repo.revoke_all_tokens(user.id)

    assert result.token_version == 5


def test_missing_user_failed_login(repo):
    with pytest.raises(LookupError):
        repo.record_failed_login(uuid4())


def test_missing_user_successful_login(repo):
    with pytest.raises(LookupError):
        repo.record_successful_login(uuid4(), 0)


def test_missing_user_revocation(repo):
    with pytest.raises(LookupError):
        repo.revoke_all_tokens(uuid4())


def test_row_locking_query(repo, user, db_session):
    statements = []

    def capture_sql(
        conn,
        cursor,
        statement,
        parameters,
        context,
        executemany,
    ):
        statements.append(statement.upper())

    connection = db_session.connection()

    event.listen(
        connection,
        "before_cursor_execute",
        capture_sql,
    )

    try:
        result = repo.get_for_update(user.id)

        assert result is not None
        assert any("FOR UPDATE" in statement for statement in statements)
    finally:
        event.remove(
            connection,
            "before_cursor_execute",
            capture_sql,
        )


def test_password_hidden_from_representation(repo, user):
    result = repo.get_for_authentication(user.email)

    assert result.password_hash not in repr(result)
    assert "password_hash" not in repr(result)


def test_duplicate_does_not_break_transaction(
    repo,
    user,
    password_hash,
):
    with pytest.raises(DuplicateUserError):
        repo.create(
            email=user.email,
            full_name="Repeated Registration",
            password_hash=password_hash,
        )

    assert repo.email_exists(user.email)
