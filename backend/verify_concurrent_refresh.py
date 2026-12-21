"""NEXUS - Concurrent refresh token verification."""

from concurrent.futures import ThreadPoolExecutor
from getpass import getpass
from threading import Barrier
from time import perf_counter

import httpx

from app.core.tokens import token_service
from app.database.session import create_session
from app.repositories.auth_session import SessionRepository
from app.repositories.user import UserRepository

BASE = "http://127.0.0.1:8000/api/v1/auth"
WORKERS = 5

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

    tokens = response.json()

    refresh_token = tokens["refresh_token"]

    claims = token_service.decode_token(
        refresh_token,
        "refresh",
    )

    original_version = claims.token_version

    print("\nPASSED: Administrator authenticated")
    print("Concurrent requests:", WORKERS)

    barrier = Barrier(WORKERS)

    def refresh_request(number):
        barrier.wait(timeout=30)

        started = perf_counter()

        result = client.post(
            f"{BASE}/refresh",
            json={"refresh_token": refresh_token},
        )

        elapsed = round(
            (perf_counter() - started) * 1000,
            2,
        )

        return {
            "request": number,
            "status": result.status_code,
            "latency": elapsed,
            "tokens": (result.json() if result.status_code == 200 else None),
        }

    with ThreadPoolExecutor(max_workers=WORKERS) as executor:
        results = list(
            executor.map(
                refresh_request,
                range(1, WORKERS + 1),
            )
        )

    print("\nCONCURRENT REQUEST REPORT")

    for result in results:
        print(
            "Request:",
            result["request"],
            "| HTTP:",
            result["status"],
            "| Latency:",
            result["latency"],
            "ms",
        )

    successful = [result for result in results if result["status"] == 200]

    rejected = [result for result in results if result["status"] == 401]

    print("\nSuccessful rotations:", len(successful))
    print("Rejected requests:", len(rejected))

    assert len(successful) == 1
    assert len(rejected) == WORKERS - 1

    print("PASSED: Single successful rotation")
    print("PASSED: Concurrent token reuse rejected")

    replacement = successful[0]["tokens"]

    response = client.get(
        f"{BASE}/me",
        headers={"Authorization": (f"Bearer {replacement['access_token']}")},
    )

    assert response.status_code == 401

    print("PASSED: Replacement access token revoked")

    response = client.post(
        f"{BASE}/refresh",
        json={
            "refresh_token": replacement["refresh_token"],
        },
    )

    assert response.status_code == 401

    print("PASSED: Replacement refresh token revoked")

with create_session() as db:
    users = UserRepository(db)
    sessions = SessionRepository(db)

    user = users.get_by_id(claims.sub)
    active = sessions.list_active(claims.sub)

    assert user is not None

    print("\nDATABASE SECURITY REPORT")
    print("Original version:", original_version)
    print("Current version:", user.token_version)
    print("Active sessions:", len(active))

    assert user.token_version == original_version + 1
    assert len(active) == 0

    print("PASSED: Single token version increment")
    print("PASSED: No active sessions remaining")

print("\nALL CONCURRENCY CHECKS PASSED")
