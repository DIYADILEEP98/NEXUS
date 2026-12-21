"""NEXUS financial investigation verification."""

import httpx
import getpass

from decimal import Decimal

BASE = "http://127.0.0.1:8000"

email = input("NEXUS email: ").strip()

password = getpass.getpass("NEXUS password: ")

with httpx.Client(
    base_url=BASE,
    timeout=60,
    trust_env=False
) as client:

    login = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": password
        }
    )

    del password

    login.raise_for_status()

    token = login.json()["access_token"]

    headers = {
        "Authorization": f"Bearer {token}"
    }

    print("\nPASS: Authentication successful")

    response = client.get(
        "/api/v1/finance/evidence/T095549",
        headers=headers
    )

    response.raise_for_status()

    data = response.json()

    print("\n" + "=" * 65)
    print("NEXUS FINANCIAL INVESTIGATION REPORT")
    print("=" * 65)

    for key, value in data.items():
        print(f"{key:30} {value}")

    assert data["vendor"] == "V159"

    assert data["department"] == "Logistics"

    assert Decimal(data["amount"]) == Decimal("38893.65")

    assert data["count"] == 112

    assert Decimal(data["median"]) == Decimal("342.96")

    assert Decimal(data["multiple"]) == Decimal("113.41")

    print("\nPASS: Transaction amount verified")

    print("PASS: Historical vendor evidence verified")

    print("PASS: Spending multiple verified")

    unauthorized = client.get(
        "/api/v1/finance/evidence/T095549"
    )

    assert unauthorized.status_code in (401, 403)

    print("PASS: Authentication protection verified")

    invalid = client.get(
        "/api/v1/finance/evidence/INVALID",
        headers=headers
    )

    assert invalid.status_code == 400

    print("PASS: Invalid transaction ID rejected")
