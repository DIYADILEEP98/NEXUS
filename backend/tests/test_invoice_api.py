"""NEXUS - End-to-end invoice API tests."""

from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.dependencies import get_db
from app.database.session import get_engine
from app.main import app

URL = "/api/v1/invoices"


@pytest.fixture
def client(
    _business_identity,
):
    """Isolate API database commits using savepoints."""

    connection = get_engine().connect()
    transaction = connection.begin()

    def override_db():
        with Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        ) as session:
            yield session

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_db

    try:
        with TestClient(app) as test_client:
            yield test_client

    finally:
        if previous is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous

        try:
            if transaction.is_active:
                transaction.rollback()
        finally:
            connection.close()


@pytest.fixture
def supplier():
    return f"NEXUS-API-{uuid4().hex[:12]}"


def payload(
    supplier,
    number=None,
    subtotal="10000",
    vat="500",
    total="10500",
    currency="AED",
    confidence=98,
    review=False,
):
    number = number or f"INV-{uuid4().hex[:12]}"

    return {
        "text": f"""
        Invoice Number: {number}
        Date: 19 December 2026
        Company: {supplier}
        Location: Dubai, UAE
        Currency: {currency}
        Subtotal: {subtotal}
        VAT: {vat}
        Total Amount: {total}
        Payment Status: Pending
        """,
        "ocr_confidence": confidence,
        "ocr_requires_review": review,
    }


def create_invoice(client, supplier, **kwargs):
    response = client.post(
        f"{URL}/process",
        json=payload(supplier, **kwargs),
    )

    assert response.status_code == 201, response.text

    return response.json()


def approve(client, invoice_id):
    return client.post(f"{URL}/{invoice_id}/approve")


def reject(client, invoice_id):
    return client.post(f"{URL}/{invoice_id}/reject")


def summary(client, supplier, currency="AED"):
    response = client.get(
        f"{URL}/supplier-summary",
        params={
            "company": supplier,
            "currency": currency,
        },
    )

    assert response.status_code == 200

    return response.json()


def create_history(client, supplier, count=5):
    for _ in range(count):
        invoice = create_invoice(client, supplier)
        response = approve(client, invoice["id"])

        assert response.status_code == 200


def test_invoice_creation(client, supplier):
    invoice = create_invoice(client, supplier)

    assert invoice["id"]
    assert invoice["company"] == supplier
    assert invoice["status"] == "pending_review"


def test_financial_values(client, supplier):
    invoice = create_invoice(client, supplier)

    assert Decimal(invoice["subtotal"]) == Decimal("10000")
    assert Decimal(invoice["vat"]) == Decimal("500")
    assert Decimal(invoice["total_amount"]) == Decimal("10500")


def test_arithmetic_validation(client, supplier):
    invoice = create_invoice(client, supplier)

    assert invoice["arithmetic_valid"] is True


def test_default_risk(client, supplier):
    invoice = create_invoice(client, supplier)

    assert invoice["risk_score"] == 0
    assert invoice["risk_level"] == "low"
    assert invoice["requires_review"] is True


def test_invoice_retrieval(client, supplier):
    invoice = create_invoice(client, supplier)

    response = client.get(f"{URL}/{invoice['id']}")

    assert response.status_code == 200
    assert response.json()["id"] == invoice["id"]


def test_missing_invoice(client):
    response = client.get(f"{URL}/{uuid4()}")

    assert response.status_code == 404


def test_invalid_uuid(client):
    response = client.get(f"{URL}/invalid-id")

    assert response.status_code == 422


def test_duplicate_detection(client, supplier):
    data = payload(supplier, number="INV-100")

    first = client.post(f"{URL}/process", json=data)
    second = client.post(f"{URL}/process", json=data)

    assert first.status_code == 201
    assert second.status_code == 409


def test_duplicate_changed_amount(client, supplier):
    create_invoice(client, supplier, number="INV-200")

    response = client.post(
        f"{URL}/process",
        json=payload(
            supplier,
            number="INV-200",
            subtotal="20000",
            vat="1000",
            total="21000",
        ),
    )

    assert response.status_code == 409


def test_approval(client, supplier):
    invoice = create_invoice(client, supplier)

    response = approve(client, invoice["id"])

    assert response.status_code == 200
    assert response.json()["status"] == "approved"
    assert response.json()["requires_review"] is False


def test_rejection(client, supplier):
    invoice = create_invoice(client, supplier)

    response = reject(client, invoice["id"])

    assert response.status_code == 200
    assert response.json()["status"] == "rejected"


def test_duplicate_approval(client, supplier):
    invoice = create_invoice(client, supplier)

    assert approve(client, invoice["id"]).status_code == 200
    assert approve(client, invoice["id"]).status_code == 409


def test_duplicate_rejection(client, supplier):
    invoice = create_invoice(client, supplier)

    assert reject(client, invoice["id"]).status_code == 200
    assert reject(client, invoice["id"]).status_code == 409


def test_rejected_invoice_approval(client, supplier):
    invoice = create_invoice(client, supplier)

    assert reject(client, invoice["id"]).status_code == 200
    assert approve(client, invoice["id"]).status_code == 409


def test_approved_invoice_rejection(client, supplier):
    invoice = create_invoice(client, supplier)

    assert approve(client, invoice["id"]).status_code == 200
    assert reject(client, invoice["id"]).status_code == 409


def test_missing_invoice_approval(client):
    assert approve(client, uuid4()).status_code == 404


def test_missing_invoice_rejection(client):
    assert reject(client, uuid4()).status_code == 404


@pytest.mark.parametrize(
    "total",
    ["100", "20000", "99999", "10501"],
)
def test_incorrect_total(client, supplier, total):
    invoice = create_invoice(client, supplier, total=total)

    assert invoice["arithmetic_valid"] is False
    assert invoice["requires_review"] is True
    assert approve(client, invoice["id"]).status_code == 409


@pytest.mark.parametrize("confidence", [0, 25, 50, 79.9])
def test_low_confidence(client, supplier, confidence):
    invoice = create_invoice(
        client,
        supplier,
        confidence=confidence,
    )

    assert invoice["audit_findings"]
    assert approve(client, invoice["id"]).status_code == 409


def test_uncertain_ocr_words(client, supplier):
    invoice = create_invoice(client, supplier, review=True)

    assert approve(client, invoice["id"]).status_code == 409


def test_zero_amount(client, supplier):
    invoice = create_invoice(
        client,
        supplier,
        subtotal="0",
        vat="0",
        total="0",
    )

    assert approve(client, invoice["id"]).status_code == 409


def test_invoice_listing(client, supplier):
    create_invoice(client, supplier)

    response = client.get(URL)

    assert response.status_code == 200
    assert response.json()["total"] >= 1


def test_pagination(client, supplier):
    create_invoice(client, supplier)
    create_invoice(client, supplier)

    response = client.get(URL, params={"limit": 1})

    assert response.status_code == 200
    assert len(response.json()["invoices"]) == 1


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": -1},
        {"limit": 101},
        {"offset": -1},
    ],
)
def test_invalid_pagination(client, params):
    response = client.get(URL, params=params)

    assert response.status_code == 422


def test_pending_review(client, supplier):
    create_invoice(client, supplier)

    response = client.get(f"{URL}/pending-review")

    assert response.status_code == 200
    assert response.json()
    assert all(item["status"] == "pending_review" for item in response.json())


def test_high_risk_endpoint(client):
    response = client.get(f"{URL}/high-risk")

    assert response.status_code == 200
    assert all(item["risk_level"] in {"high", "critical"} for item in response.json())


def test_empty_supplier_summary(client, supplier):
    result = summary(client, supplier)

    assert Decimal(result["total_expenditure"]) == Decimal("0")


def test_approved_supplier_expenditure(client, supplier):
    create_history(client, supplier, count=3)

    result = summary(client, supplier)

    assert Decimal(result["total_expenditure"]) == Decimal("31500")


def test_pending_expenditure_excluded(client, supplier):
    create_invoice(client, supplier)

    result = summary(client, supplier)

    assert Decimal(result["total_expenditure"]) == Decimal("0")


def test_rejected_expenditure_excluded(client, supplier):
    invoice = create_invoice(client, supplier)

    assert reject(client, invoice["id"]).status_code == 200

    result = summary(client, supplier)

    assert Decimal(result["total_expenditure"]) == Decimal("0")


def test_currency_isolation(client, supplier):
    create_history(client, supplier, count=2)

    result = summary(client, supplier, currency="USD")

    assert Decimal(result["total_expenditure"]) == Decimal("0")


def test_supplier_anomaly_detection(client, supplier):
    create_history(client, supplier)

    invoice = create_invoice(
        client,
        supplier,
        subtotal="100000",
        vat="5000",
        total="105000",
    )

    assert invoice["amount_anomaly"] is True
    assert invoice["risk_score"] >= 40
    assert approve(client, invoice["id"]).status_code == 409


def test_normal_supplier_payment(client, supplier):
    create_history(client, supplier)

    invoice = create_invoice(client, supplier)

    assert invoice["amount_anomaly"] is False
    assert approve(client, invoice["id"]).status_code == 200


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"text": ""},
        {"text": "Invalid invoice"},
        {"text": "Subtotal: 100"},
        {"text": "Example", "ocr_confidence": 101},
        {"text": "Example", "ocr_confidence": -1},
        {"text": "Example", "unexpected": True},
    ],
)
def test_invalid_invoice_input(client, body):
    response = client.post(f"{URL}/process", json=body)

    assert response.status_code == 422


@pytest.mark.parametrize("currency", ["A", "123", "USDD", "A1D"])
def test_invalid_currency(client, supplier, currency):
    response = client.get(
        f"{URL}/supplier-summary",
        params={"company": supplier, "currency": currency},
    )

    assert response.status_code == 422


def test_blank_supplier(client):
    response = client.get(
        f"{URL}/supplier-summary",
        params={"company": "   "},
    )

    assert response.status_code == 422


def test_openapi_registration(client):
    paths = client.get("/openapi.json").json()["paths"]

    expected = [
        URL,
        f"{URL}/process",
        f"{URL}/pending-review",
        f"{URL}/high-risk",
        f"{URL}/supplier-summary",
        f"{URL}/{{invoice_id}}",
        f"{URL}/{{invoice_id}}/approve",
        f"{URL}/{{invoice_id}}/reject",
    ]

    for endpoint in expected:
        assert endpoint in paths
