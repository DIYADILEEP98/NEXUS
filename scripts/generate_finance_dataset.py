"""NEXUS - Synthetic Enterprise Financial Dataset Generator."""

import csv
import random
import calendar

from pathlib import Path
from collections import Counter
from decimal import Decimal


ROOT = Path(__file__).resolve().parents[1]

out = ROOT / "demo-data" / "finance-v1"

out.mkdir(parents=True, exist_ok=True)

rng = random.Random(42)


months = [
    f"{y}-{m:02}"
    for y in range(2024, 2027)
    for m in range(1, 13)
]


depts = {
    "Marketing": (45000, "Advertising"),
    "Operations": (120000, "Materials"),
    "Information Technology": (35000, "Software"),
    "Human Resources": (25000, "Training"),
    "Sales": (60000, "Distribution"),
    "Finance": (30000, "Professional fees"),
    "Logistics": (80000, "Freight"),
    "Facilities": (55000, "Maintenance"),
}


def write(name, header, rows):

    with (out / name).open(
        "x",
        newline="",
        encoding="utf-8"
    ) as f:

        writer = csv.writer(f)

        writer.writerow(header.split())

        writer.writerows(rows)


def money(cents):

    return f"{cents // 100}.{cents % 100:02}"


def day(month):

    year, month_number = map(int, month.split("-"))

    maximum = calendar.monthrange(
        year,
        month_number
    )[1]

    return f"{month}-{rng.randint(1, maximum):02}"


print("=" * 65)
print("NEXUS - ENTERPRISE FINANCIAL DATA GENERATOR")
print("=" * 65)


cities = [
    "Dubai",
    "Abu Dhabi",
    "Sharjah",
    "Ajman",
    "Al Ain",
]


sectors = [
    "Retail",
    "Construction",
    "Manufacturing",
    "Wholesale",
    "Hospitality",
]


print("\n[1] Generating customer records...")


customers = [
    (
        f"C{i:04}",
        f"Demo Customer {i:04}",
        rng.choice(cities),
        rng.choice(sectors)
    )
    for i in range(1, 2001)
]


print("Customers:", len(customers))


print("\n[2] Generating vendor records...")


vendors = [
    (
        f"V{i:03}",
        f"Demo Vendor {i:03}",
        rng.choice(cities),
        list(depts)[(i - 1) % 8]
    )
    for i in range(1, 501)
]


print("Vendors:", len(vendors))


pool = {
    department: [
        vendor[0]
        for vendor in vendors
        if vendor[3] == department
    ]
    for department in depts
}


budgets = []
ledger = []
labels = []


print("\n[3] Generating financial transactions...")


for j, month in enumerate(months):

    growth = 1 + j * 0.006

    seasonal = [
        1,
        1,
        1.03,
        1,
        0.97,
        0.95,
        0.85,
        0.87,
        1,
        1.07,
        1.12,
        1.15
    ][j % 12]

    for dept, (base, category) in depts.items():

        budget = round(base * 100 * growth)

        budgets.append([
            month,
            dept,
            money(budget)
        ])

        factor = rng.uniform(0.83, 1.09)

        for _ in range(200):

            amount = max(
                1,
                round(
                    budget / 200
                    * factor
                    * rng.lognormvariate(-0.32, 0.8)
                )
            )

            ledger.append([
                day(month),
                "expense",
                dept,
                category,
                rng.choice(pool[dept]),
                amount
            ])

    for _ in range(1178 if j < 28 else 1177):

        amount = max(
            1,
            round(
                50000
                * growth
                * seasonal
                * rng.lognormvariate(-0.5, 1)
            )
        )

        ledger.append([
            day(month),
            "revenue",
            "Sales",
            "Product sales",
            rng.choice(customers)[0],
            amount
        ])

    print(
        f"Processed {month} | "
        f"Total records: {len(ledger):,}"
    )


ledger.sort(key=lambda row: row[0])


print("\n[4] Injecting expense anomalies...")


spikes = rng.sample(
    [
        i
        for i, row in enumerate(ledger)
        if row[1] == "expense"
    ],
    250
)


for i in spikes:

    original = ledger[i][-1]

    ledger[i][-1] *= 15

    labels.append([
        f"T{i+1:06}",
        "expense_spike",
        money(original)
    ])


print("Injected anomalies:", len(labels))


print("\n[5] Preparing transaction records...")


rows = [
    [
        f"T{i:06}",
        *row[:-1],
        money(row[-1]),
        "AED"
    ]
    for i, row in enumerate(ledger, 1)
]


print("\n[6] Running data integrity checks...")


assert len(rows) == 100000

assert len(budgets) == 288

assert len({r[0] for r in rows}) == len(rows)

assert len({r[0] for r in labels}) == 250

assert all(
    Decimal(r[6]) > 0
    for r in rows
)

assert all(
    Decimal(rows[int(k[1:]) - 1][6])
    == 15 * Decimal(v)
    for k, _, v in labels
)

assert len({
    r[1][:7]
    for r in rows
}) == 36

assert Counter(
    r[2] for r in rows
) == {
    "expense": 57600,
    "revenue": 42400
}


print("PASS: Transaction count")
print("PASS: Unique transaction IDs")
print("PASS: Budget count")
print("PASS: Positive financial amounts")
print("PASS: Anomaly integrity")
print("PASS: Financial period coverage")
print("PASS: Transaction distribution")


print("\n[7] Exporting datasets...")


write(
    "customers.csv",
    "customer_id name city sector",
    customers
)

write(
    "vendors.csv",
    "vendor_id name city department",
    vendors
)

write(
    "budgets.csv",
    "month department budget_aed",
    budgets
)

write(
    "transactions.csv",
    "transaction_id date type department category party_id amount currency",
    rows
)

write(
    "labels.csv",
    "transaction_id injection original_aed",
    labels
)


print("\n" + "=" * 65)
print("NEXUS FINANCIAL DATASET SUMMARY")
print("=" * 65)

print("Transactions:", len(rows))
print("Customers:", len(customers))
print("Vendors:", len(vendors))
print("Departments:", len(depts))
print("Budgets:", len(budgets))
print("Anomalies:", len(labels))
print("Months:", len(months))


for kind in ("revenue", "expense"):

    total = sum(
        Decimal(r[6])
        for r in rows
        if r[2] == kind
    )

    print(kind, f"AED {total:,.2f}")


print("\nDataset saved successfully")
print("Location:", out)

print("=" * 65)
