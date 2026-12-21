"""NEXUS authenticated financial ingestion benchmark."""

import getpass
import json
import time

from pathlib import Path
from datetime import datetime, timezone

import httpx


ROOT = Path(__file__).resolve().parents[1]

FILE = ROOT / "demo-data" / "finance-v1" / "transactions.csv"

OUTPUT = ROOT / "evaluations" / "finance" / "results"

OUTPUT.mkdir(parents=True, exist_ok=True)


if not FILE.exists():
    raise SystemExit("Financial dataset missing.")


print("=" * 65)
print("NEXUS FINANCIAL INGESTION BENCHMARK")
print("=" * 65)

email = input("NEXUS email: ").strip()

password = getpass.getpass("NEXUS password: ")


with httpx.Client(
    base_url="http://127.0.0.1:8000",
    timeout=180,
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

    print("\nPASS: Authentication successful")

    print("\nUploading financial transactions...")

    start = time.perf_counter()

    with FILE.open("rb") as file:

        response = client.post(
            "/api/v1/finance/preview",
            headers={
                "Authorization": f"Bearer {token}"
            },
            files={
                "file": (
                    FILE.name,
                    file,
                    "text/csv"
                )
            }
        )

    duration = time.perf_counter() - start

    if response.status_code != 200:

        print("HTTP status:", response.status_code)
        print(response.text[:500])

        raise SystemExit(
            "Financial ingestion failed."
        )

    result = response.json()


result["duration_seconds"] = round(duration, 4)

result["transactions_per_second"] = round(
    result["rows"] / duration,
    2
)

result["dataset_size_mb"] = round(
    FILE.stat().st_size / (1024 * 1024),
    2
)


print("\n" + "=" * 65)
print("FINANCIAL DATA QUALITY REPORT")
print("=" * 65)

print("Total transactions:", result["rows"])

print("Valid transactions:", result["valid"])

print("Rejected transactions:", result["rejected"])

print("Data quality:", result["quality_pct"], "%")

print("Ready for import:", result["ready"])

print("Dataset size:", result["dataset_size_mb"], "MB")

print("Execution time:", result["duration_seconds"], "seconds")

print(
    "Transactions per second:",
    result["transactions_per_second"]
)

print("\nFINANCIAL TOTALS")

print(
    "Revenue: AED",
    result["valid_totals_aed"]["revenue"]
)

print(
    "Expenses: AED",
    result["valid_totals_aed"]["expense"]
)

print(
    "Operating surplus: AED",
    result["operating_surplus_aed"]
)

print("\nDetected validation issues:")

print(json.dumps(result["errors"], indent=2))


timestamp = datetime.now(timezone.utc).strftime(
    "%Y%m%d_%H%M%S_%f"
)

report = OUTPUT / f"finance_ingestion_{timestamp}.json"

report.write_text(
    json.dumps(result, indent=2),
    encoding="utf-8"
)

print("\nBenchmark report saved:")
print(report)
