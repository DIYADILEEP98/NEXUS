"""NEXUS - Knowledge management API tests."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.main import app

BASE = "/api/v1/knowledge"
MODULE = "app.api.v1.knowledge_management"


@pytest.fixture
def client(
    _business_identity,
):
    with TestClient(app) as test_client:
        yield test_client


def make_file(name="policy.txt"):
    return ("files", (name, b"Enterprise policy document.", "text/plain"))


def make_result(duplicate=False):
    return SimpleNamespace(
        document_id=uuid4(),
        total_chunks=3,
        duplicate=duplicate,
    )


def make_document():
    now = datetime.now(UTC)

    return SimpleNamespace(
        id=uuid4(),
        source="finance_policy.txt",
        document_type="txt",
        department="Finance",
        total_chunks=3,
        total_characters=1500,
        status="indexed",
        created_at=now,
        updated_at=now,
    )


def test_batch_success(client):
    with patch(
        f"{MODULE}.upload_knowledge",
        new_callable=AsyncMock,
    ) as upload:
        upload.side_effect = [make_result(), make_result()]

        response = client.post(
            f"{BASE}/batch-upload",
            files=[make_file("a.txt"), make_file("b.txt")],
            data={"department": "Finance"},
        )

    assert response.status_code == 200
    data = response.json()

    assert data["total_files"] == 2
    assert data["indexed"] == 2
    assert data["duplicates"] == 0
    assert data["failed"] == 0
    assert data["new_vectors"] == 6


def test_duplicate_document(client):
    with patch(
        f"{MODULE}.upload_knowledge",
        new_callable=AsyncMock,
    ) as upload:
        upload.return_value = make_result(True)

        response = client.post(
            f"{BASE}/batch-upload",
            files=[make_file()],
        )

    assert response.status_code == 200
    data = response.json()

    assert data["duplicates"] == 1
    assert data["indexed"] == 0
    assert data["new_vectors"] == 0


def test_partial_failure(client):
    with patch(
        f"{MODULE}.upload_knowledge",
        new_callable=AsyncMock,
    ) as upload:
        upload.side_effect = [
            make_result(),
            HTTPException(422, "Invalid document"),
            make_result(True),
        ]

        response = client.post(
            f"{BASE}/batch-upload",
            files=[
                make_file("a.txt"),
                make_file("b.txt"),
                make_file("c.txt"),
            ],
        )

    assert response.status_code == 200
    data = response.json()

    assert data["indexed"] == 1
    assert data["duplicates"] == 1
    assert data["failed"] == 1
    assert data["new_vectors"] == 3
    assert data["results"][1]["status"] == "failed"


def test_embedding_failure_recovery(client):
    with patch(
        f"{MODULE}.upload_knowledge",
        new_callable=AsyncMock,
    ) as upload:
        upload.side_effect = [
            HTTPException(503, "Embedding unavailable"),
            make_result(),
        ]

        first = client.post(
            f"{BASE}/batch-upload",
            files=[make_file()],
        )

        second = client.post(
            f"{BASE}/batch-upload",
            files=[make_file()],
        )

    assert first.status_code == 200
    assert first.json()["failed"] == 1
    assert second.status_code == 200
    assert second.json()["indexed"] == 1


def test_missing_files(client):
    response = client.post(f"{BASE}/batch-upload")

    assert response.status_code == 422


def test_excessive_files(client):
    response = client.post(
        f"{BASE}/batch-upload",
        files=[make_file(f"{i}.txt") for i in range(11)],
    )

    assert response.status_code == 400


def test_invalid_department(client):
    response = client.post(
        f"{BASE}/batch-upload",
        files=[make_file()],
        data={"department": "   "},
    )

    assert response.status_code == 422


def test_batch_size_limit(client):
    with patch(f"{MODULE}.MAX_BATCH_SIZE", 1):
        response = client.post(
            f"{BASE}/batch-upload",
            files=[make_file()],
        )

    assert response.status_code == 413


def test_list_documents(client):
    with patch(f"{MODULE}.KnowledgeRepository") as repository:
        repo = repository.return_value

        repo.list_documents.return_value = [make_document()]
        repo.count_documents.return_value = 1

        response = client.get(f"{BASE}/documents")

    assert response.status_code == 200
    data = response.json()

    assert data["total_documents"] == 1
    assert len(data["documents"]) == 1
    assert data["documents"][0]["department"] == "Finance"
    assert response.headers["cache-control"] == "no-store"


def test_empty_document_list(client):
    with patch(f"{MODULE}.KnowledgeRepository") as repository:
        repo = repository.return_value

        repo.list_documents.return_value = []
        repo.count_documents.return_value = 0

        response = client.get(f"{BASE}/documents")

    assert response.status_code == 200
    assert response.json()["documents"] == []


def test_document_details(client):
    document = make_document()

    with patch(f"{MODULE}.KnowledgeRepository") as repository:
        repository.return_value.get_document.return_value = document

        response = client.get(f"{BASE}/documents/{document.id}")

    assert response.status_code == 200
    data = response.json()

    assert data["id"] == str(document.id)
    assert data["source"] == "finance_policy.txt"
    assert data["total_chunks"] == 3


def test_document_not_found(client):
    with patch(f"{MODULE}.KnowledgeRepository") as repository:
        repository.return_value.get_document.return_value = None

        response = client.get(f"{BASE}/documents/{uuid4()}")

    assert response.status_code == 404


def test_invalid_document_id(client):
    response = client.get(f"{BASE}/documents/invalid-id")

    assert response.status_code == 422


@pytest.mark.parametrize(
    "query",
    [
        "offset=-1",
        "limit=0",
        "limit=101",
        "limit=invalid",
    ],
)
def test_invalid_pagination(client, query):
    response = client.get(f"{BASE}/documents?{query}")

    assert response.status_code == 422


def test_valid_pagination(client):
    with patch(f"{MODULE}.KnowledgeRepository") as repository:
        repo = repository.return_value

        repo.list_documents.return_value = []
        repo.count_documents.return_value = 25

        response = client.get(f"{BASE}/documents?offset=10&limit=5")

        repo.list_documents.assert_called_once_with(
            offset=10,
            limit=5,
        )

    assert response.status_code == 200
    assert response.json()["offset"] == 10
    assert response.json()["limit"] == 5


def test_openapi_registration(client):
    paths = client.get("/openapi.json").json()["paths"]

    assert f"{BASE}/batch-upload" in paths
    assert f"{BASE}/documents" in paths
    assert f"{BASE}/documents/{{document_id}}" in paths
