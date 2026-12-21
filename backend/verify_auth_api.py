"""NEXUS - Live authentication API verification."""

from getpass import getpass

import httpx

BASE = "http://127.0.0.1:8000/api/v1/auth"

email = input("Administrator email: ").strip()
password = getpass("Administrator password: ")

with httpx.Client(timeout=30, trust_env=False) as client:
    response = client.get(f"{BASE}/me")

    assert response.status_code == 401
    print("PASSED: Anonymous access blocked")

    response = client.post(
        f"{BASE}/login",
        json={
            "email": email,
            "password": password,
        },
    )

    if response.status_code != 200:
        print("Login failed:", response.status_code)
        raise SystemExit(1)

    print("PASSED: Administrator login")

    tokens = response.json()

    access = tokens["access_token"]
    refresh = tokens["refresh_token"]

    assert access
    assert refresh
    assert access != refresh

    print("PASSED: Token pair generated")
    print("Expiration:", tokens["expires_in"], "seconds")

    assert tokens["token_type"] == "bearer"

    print("PASSED: Bearer authentication")

    assert response.headers.get("cache-control") == "no-store"

    print("PASSED: Token caching disabled")

    headers = {
        "Authorization": f"Bearer {access}",
    }

    response = client.get(
        f"{BASE}/me",
        headers=headers,
    )

    assert response.status_code == 200

    profile = response.json()

    print("PASSED: Protected profile retrieved")

    assert profile["role"] == "admin"
    assert profile["is_active"] is True
    assert profile["is_verified"] is True

    print("PASSED: Administrator identity verified")

    print("\nADMINISTRATOR PROFILE")
    print("Name:", profile["full_name"])
    print("Role:", profile["role"])
    print("Department:", profile["department"])
    print("Active:", profile["is_active"])
    print("Verified:", profile["is_verified"])

    forbidden = {
        "password",
        "password_hash",
        "token_version",
        "failed_login_attempts",
    }

    assert not forbidden.intersection(profile)

    print("\nPASSED: Sensitive fields excluded")

    response = client.get(
        f"{BASE}/me",
        headers={
            "Authorization": f"Bearer {refresh}",
        },
    )

    assert response.status_code == 401
    print("PASSED: Refresh token misuse blocked")

    response = client.get(
        f"{BASE}/me",
        headers={
            "Authorization": "Bearer invalid-token",
        },
    )

    assert response.status_code == 401
    print("PASSED: Invalid token rejected")

    response = client.post(
        f"{BASE}/logout",
        headers=headers,
    )

    assert response.status_code == 200
    print("PASSED: Secure logout")

    response = client.get(
        f"{BASE}/me",
        headers=headers,
    )

    assert response.status_code == 401
    print("PASSED: Revoked token rejected")

    response = client.post(
        f"{BASE}/logout",
        headers=headers,
    )

    assert response.status_code == 401
    print("PASSED: Repeated logout rejected")

print("\nALL 13 LIVE AUTHENTICATION CHECKS PASSED")
