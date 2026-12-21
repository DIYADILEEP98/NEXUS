"""NEXUS - Authentication session security tests."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import event

from app.core.passwords import password_service
from app.core.tokens import token_service
from app.repositories.auth_session import SessionRepository
from app.repositories.user import UserRepository


@pytest.fixture
def repo(db_session):
    return SessionRepository(db_session)


@pytest.fixture(scope="module")
def password_hash():
    return password_service.hash_password(password_service.generate_password())


@pytest.fixture
def user(db_session, password_hash):
    return UserRepository(db_session).create(
        email=f"session-{uuid4().hex}@example.com",
        full_name="Session Test User",
        password_hash=password_hash,
    )


def make_token(user):
    token = token_service.create_refresh_token(
        user.id,
        user.token_version,
    )

    claims = token_service.decode_token(token, "refresh")

    return token, claims


@pytest.fixture
def session_data(repo, user):
    token, claims = make_token(user)

    session = repo.create(token, claims)

    return session, token, claims


def test_session_creation(session_data):
    session, _, claims = session_data

    assert session.id is not None
    assert session.user_id == claims.sub
    assert session.token_id == claims.jti
    assert session.family_id is not None


def test_session_defaults(session_data):
    session, _, _ = session_data

    assert session.rotation_count == 0
    assert session.revoked_at is None
    assert session.revocation_reason is None
    assert session.last_used_at is None
    assert session.replaced_by_token_id is None


def test_token_fingerprint(session_data):
    session, token, _ = session_data

    assert len(session.token_hash) == 64
    assert session.token_hash != token


def test_correct_token_match(repo, session_data):
    session, token, _ = session_data

    assert repo.matches_token(session, token)


def test_wrong_token_rejected(repo, session_data):
    session, _, _ = session_data

    assert not repo.matches_token(session, "invalid")


def test_active_session(repo, session_data):
    session, _, _ = session_data

    assert repo.is_active(session)


def test_session_lookup(repo, session_data):
    session, _, claims = session_data

    result = repo.get_by_token_id(claims.jti)

    assert result.id == session.id


def test_unknown_token(repo):
    assert repo.get_by_token_id(uuid4()) is None


def test_unknown_locked_token(repo):
    assert repo.get_for_update(uuid4()) is None


def test_reject_access_token(repo, user):
    token = token_service.create_access_token(user.id, 0)
    claims = token_service.decode_token(token, "access")

    with pytest.raises(ValueError):
        repo.create(token, claims)


def test_negative_rotation_count(repo, user):
    token, claims = make_token(user)

    with pytest.raises(ValueError):
        repo.create(token, claims, rotation_count=-1)


def test_expired_token_rejected(repo, user):
    token, claims = make_token(user)

    expired = claims.model_copy(update={"exp": 1})

    with pytest.raises(ValueError):
        repo.create(token, expired)


def test_expired_session(repo, session_data):
    session, _, _ = session_data

    expired = datetime.now(UTC) - timedelta(minutes=1)

    from types import SimpleNamespace

    record = SimpleNamespace(
        revoked_at=None,
        expires_at=expired,
    )

    assert not repo.is_active(record)
    assert session.id is not None


def test_rotation(repo, user, session_data):
    old, _, _ = session_data

    token, claims = make_token(user)

    new = repo.rotate(old, token, claims)

    assert new.id != old.id
    assert new.rotation_count == 1
    assert new.family_id == old.family_id
    assert new.user_id == old.user_id


def test_rotation_revokes_previous(repo, user, session_data):
    old, _, _ = session_data

    token, claims = make_token(user)

    new = repo.rotate(old, token, claims)

    assert not repo.is_active(old)
    assert repo.is_active(new)
    assert old.revocation_reason == "rotated"
    assert old.replaced_by_token_id == new.token_id
    assert old.last_used_at is not None


def test_multiple_rotations(repo, user, session_data):
    current, _, _ = session_data
    original_family = current.family_id

    for count in range(1, 6):
        token, claims = make_token(user)

        current = repo.rotate(current, token, claims)

        assert current.rotation_count == count
        assert current.family_id == original_family

    assert len(repo.list_active(user.id)) == 1


def test_replay_rejected(repo, user, session_data):
    old, _, _ = session_data

    token, claims = make_token(user)

    repo.rotate(old, token, claims)

    another_token, another_claims = make_token(user)

    with pytest.raises(ValueError):
        repo.rotate(old, another_token, another_claims)


def test_wrong_owner_rejected(repo, user, session_data):
    old, _, _ = session_data

    token, claims = make_token(user)

    invalid = claims.model_copy(update={"sub": uuid4()})

    with pytest.raises(ValueError):
        repo.rotate(old, token, invalid)


def test_wrong_version_rejected(repo, user, session_data):
    old, _, _ = session_data

    token, claims = make_token(user)

    invalid = claims.model_copy(update={"token_version": 999})

    with pytest.raises(ValueError):
        repo.rotate(old, token, invalid)


def test_identical_token_rejected(repo, session_data):
    old, token, claims = session_data

    with pytest.raises(ValueError):
        repo.rotate(old, token, claims)


def test_family_revocation(repo, user, session_data):
    session, _, _ = session_data

    count = repo.revoke_family(
        user.id,
        session.family_id,
    )

    assert count == 1
    assert not repo.is_active(session)
    assert session.revocation_reason == "token_reuse_detected"


def test_family_isolation(repo, user, session_data):
    first, _, _ = session_data

    token, claims = make_token(user)

    second = repo.create(token, claims)

    assert first.family_id != second.family_id

    repo.revoke_family(user.id, first.family_id)

    assert not repo.is_active(first)
    assert repo.is_active(second)


def test_repeated_revocation(repo, user, session_data):
    session, _, _ = session_data

    assert repo.revoke_family(user.id, session.family_id) == 1
    assert repo.revoke_family(user.id, session.family_id) == 0


def test_global_logout(repo, user):
    for _ in range(5):
        token, claims = make_token(user)
        repo.create(token, claims)

    assert len(repo.list_active(user.id)) == 5
    assert repo.revoke_all(user.id) == 5
    assert repo.list_active(user.id) == []


def test_empty_session_list(repo, user):
    assert repo.list_active(user.id) == []


def test_unknown_user_revocation(repo):
    assert repo.revoke_all(uuid4()) == 0


def test_wrong_user_family_revocation(repo, session_data):
    session, _, _ = session_data

    count = repo.revoke_family(
        uuid4(),
        session.family_id,
    )

    assert count == 0
    assert repo.is_active(session)


def test_session_representation(session_data):
    session, token, _ = session_data

    assert token not in repr(session)
    assert session.token_hash not in repr(session)


def test_row_locking(repo, session_data, db_session):
    session, _, _ = session_data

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
        result = repo.get_for_update(session.token_id)

        assert result is not None
        assert any("FOR UPDATE" in sql for sql in statements)

    finally:
        event.remove(
            connection,
            "before_cursor_execute",
            capture_sql,
        )
