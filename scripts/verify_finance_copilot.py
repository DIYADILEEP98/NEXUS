import getpass
import json
import httpx

from decimal import Decimal


BASE = "http://127.0.0.1:8000"


with httpx.Client(
    timeout=120.0,
    trust_env=False,
) as client:

    print("NEXUS FINANCIAL COPILOT TEST")

    email = input("Email: ").strip()

    password = getpass.getpass("Password: ")

    login = client.post(
        BASE + "/api/v1/auth/login",
        json={
            "email": email,
            "password": password,
        },
    )

    login.raise_for_status()

    token = login.json()["access_token"]

    print("PASS: Authentication successful")

    headers = {
        "Authorization": f"Bearer {token}"
    }

    cases = [
        (
            "What is our projected operating surplus for Q1 2027?",
            "summary",
        ),
        (
            "What happens if revenue decreases by 10%?",
            "revenue_down",
        ),
        (
            "What happens if expenses increase by 10%?",
            "expenses_up",
        ),
    ]

    for question, expected_intent in cases:

        print("\n" + "=" * 60)
        print("QUESTION:", question)

        response = client.post(
            BASE + "/api/v1/finance/copilot",
            headers=headers,
            json={"question": question},
        )

        if response.status_code != 200:
            print("FAILED:", response.status_code)
            print(response.text)
            raise SystemExit(1)

        data = response.json()

        result = data["result"]

        print("Model:", data["model"])
        print("Intent:", data["intent"])
        print("Assumption:", result["assumption"])

        print(
            "Revenue:",
            f"AED {float(result['revenue']):,.2f}"
        )

        print(
            "Expenses:",
            f"AED {float(result['expenses']):,.2f}"
        )

        print(
            "Surplus:",
            f"AED {float(result['surplus']):,.2f}"
        )

        print("Margin:", result["margin"], "%")
        print("Explanation:", data["explanation"])
        print("Latency:", data["latency_ms"], "ms")

        assert data["intent"] == expected_intent

        assert (
            Decimal(str(result["revenue"]))
            - Decimal(str(result["expenses"]))
            == Decimal(str(result["surplus"]))
        )

        print("PASS: Intent and arithmetic validated")

    print("\nALL COPILOT TESTS PASSED")
