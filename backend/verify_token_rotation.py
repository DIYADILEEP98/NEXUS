"""NEXUS - Live refresh token security verification."""

from getpass import getpass

import httpx

from app.core.tokens import token_service
from app.database.session import create_session
from app.repositories.auth_session import SessionRepository
from app.repositories.user import UserRepository

BASE = "http://127.0.0.1:8000/api/v1/auth"

email = input("Administrator email: ").strip()
password = getpass("Administrator password: ")

with httpx.Client(timeout=60, trust_env=False) as client:
    response = client.post(
        f"{BASE}/login",
        json={
            "email": email,
            "password": password,
        },
    )

    if response.status_code != 200:
        raise SystemExit(f"Login failed: {response.status_code}")

    original = response.json()

    print("PASSED: Administrator login")

    first_access = original["access_token"]
    first_refresh = original["refresh_token"]

    first_claims = token_service.decode_token(
        first_refresh,
        "refresh",
    )

    user_id = first_claims.sub
    original_version = first_claims.token_version

    with create_session() as db:
        sessions = SessionRepository(db)

        first_session = sessions.get_by_token_id(first_claims.jti)

        assert first_session is not None
        assert sessions.is_active(first_session)

        family_id = first_session.family_id

        print("PASSED: Persistent session creation")

        assert first_session.token_hash != first_refresh
        assert sessions.matches_token(
            first_session,
            first_refresh,
        )

        print("PASSED: Refresh token fingerprint stored")

    response = client.post(
        f"{BASE}/refresh",
        json={"refresh_token": first_refresh},
    )

    assert response.status_code == 200, response.status_code

    rotated = response.json()

    second_access = rotated["access_token"]
    second_refresh = rotated["refresh_token"]

    assert first_access != second_access
    assert first_refresh != second_refresh

    print("PASSED: Token rotation")

    second_claims = token_service.decode_token(
        second_refresh,
        "refresh",
    )

    assert first_claims.jti != second_claims.jti

    print("PASSED: Unique token identifiers")

    with create_session() as db:
        sessions = SessionRepository(db)

        old = sessions.get_by_token_id(first_claims.jti)
        new = sessions.get_by_token_id(second_claims.jti)

        assert old.revocation_reason == "rotated"
        assert old.revoked_at is not None
        assert old.replaced_by_token_id == new.token_id

        print("PASSED: Previous refresh token invalidated")

        assert new.family_id == family_id
        assert new.rotation_count == 1
        assert sessions.is_active(new)

        print("PASSED: Token family continuity")

    response = client.get(
        f"{BASE}/me",
        headers={
            "Authorization": f"Bearer {second_access}",
        },
    )

    assert response.status_code == 200
    assert response.json()["role"] == "admin"

    print("PASSED: Rotated access token accepted")

    print("\nTesting refresh token reuse...")

    response = client.post(
        f"{BASE}/refresh",
        json={"refresh_token": first_refresh},
    )

    assert response.status_code == 401

    print("PASSED: Replayed refresh token rejected")

    response = client.get(
        f"{BASE}/me",
        headers={
            "Authorization": f"Bearer {second_access}",
        },
    )

    assert response.status_code == 401

    print("PASSED: Forced access token revocation")

    response = client.post(
        f"{BASE}/refresh",
        json={"refresh_token": second_refresh},
    )

    assert response.status_code == 401

    print("PASSED: Replacement refresh token revoked")

    with create_session() as db:
        users = UserRepository(db)
        sessions = SessionRepository(db)

        user = users.get_by_id(user_id)

        assert user is not None
        assert user.token_version == original_version + 1

        print("PASSED: Database token version incremented")

        revoked = sessions.get_by_token_id(second_claims.jti)

        assert revoked.revocation_reason == "token_reuse_detected"
        assert revoked.revoked_at is not None

        print("PASSED: Replay event recorded")

        active = sessions.list_active(user_id)

        assert len(active) == 0

        print("PASSED: All account sessions revoked")

        print("\nNEXUS SECURITY REPORT")
        print("Original token version:", original_version)
        print("Current token version:", user.token_version)
        print("Active sessions:", len(active))
        print("Revocation reason:", revoked.revocation_reason)

print("\nALL 14 SECURITY CHECKS PASSED")
