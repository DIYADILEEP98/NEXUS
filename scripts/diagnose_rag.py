import httpx
import getpass
import json
from pathlib import Path
from datetime import datetime

BASE = "http://localhost:3000"

QUESTION = (
    "How many days in advance must leave requests be submitted?"
)

OUTPUT = Path("evaluations/rag/results")
OUTPUT.mkdir(parents=True, exist_ok=True)

print("=" * 65)
print("NEXUS - RAG FAILURE DIAGNOSTICS")
print("=" * 65)

email = input("NEXUS email: ").strip()
password = getpass.getpass("NEXUS password: ")

with httpx.Client(
    base_url=BASE,
    headers={"Origin": BASE},
    timeout=260,
    trust_env=False,
) as client:

    login = client.post(
        "/api/auth/login",
        json={
            "email": email,
            "password": password
        }
    )

    del password

    login.raise_for_status()

    print("\nPASS: Authentication successful")

    print("\n[1] INDEXED DOCUMENTS")
    print("-" * 65)

    offset = 0
    documents = []

    while True:
        response = client.get(
            f"/api/knowledge?action=documents&offset={offset}"
        )

        response.raise_for_status()

        data = response.json()
        items = data["documents"]

        documents.extend(items)
        offset += len(items)

        if offset >= data["total_documents"] or not items:
            break

    for doc in documents:
        print(
            doc["source"],
            "|",
            doc["department"],
            "|",
            doc["total_chunks"],
            "chunks"
        )

    evidence = {
        "question": QUESTION,
        "documents": documents,
        "experiments": []
    }

    for department in [None, "Human Resources"]:

        print("\n" + "=" * 65)

        print(
            "DEPARTMENT:",
            department or "All departments"
        )

        payload = {
            "query": QUESTION,
            "department": department
        }

        print("\n[2] RETRIEVED PASSAGES")

        search = client.post(
            "/api/knowledge?action=search",
            json=payload
        )

        search.raise_for_status()
        retrieval = search.json()

        for item in retrieval["results"]:

            print("\n" + "-" * 65)

            print("Source:", item["source"])

            print("Rank:", item["rank"])

            print("Department:", item["department"])

            print(
                "Similarity:",
                round(item["similarity"], 4)
            )

            print("\nContent:")
            print(item["content"])

        print("\n[3] AI ANSWER")

        answer = client.post(
            "/api/knowledge?action=ask",
            json=payload
        )

        answer.raise_for_status()
        result = answer.json()

        print("Answer:", result["answer"])
        print("Status:", result["status"])
        print("Model:", result["model"])
        print("Latency:", result["latency_ms"], "ms")

        print("\n[4] CITATION EVIDENCE")

        for citation in result["citations"]:

            print("\nSource:", citation["source"])
            print("Quote:", citation["quote"])
            print("Chunk:", citation["chunk_id"])

        evidence["experiments"].append({
            "department": department,
            "retrieval": retrieval,
            "generation": result
        })

    filename = OUTPUT / (
        "hr02_diagnostic_"
        + datetime.now().strftime("%Y%m%d_%H%M%S")
        + ".json"
    )

    filename.write_text(
        json.dumps(evidence, indent=2),
        encoding="utf-8"
    )

    print("\n" + "=" * 65)
    print("DIAGNOSTICS COMPLETED")
    print("Saved:", filename)
    print("=" * 65)
