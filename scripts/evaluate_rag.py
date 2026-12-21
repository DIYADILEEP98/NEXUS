"""NEXUS - Automated RAG evaluation engine."""

import csv
import getpass
import json
import math
import re
import statistics
import time

from datetime import datetime, timezone
from pathlib import Path

import httpx


ROOT = Path(__file__).resolve().parents[1]

DATASET = ROOT / "evaluations" / "rag" / "questions.json"
OUTPUT = ROOT / "evaluations" / "rag" / "results"
DOCUMENTS = ROOT / "demo-data" / "knowledge"

BASE_URL = "http://localhost:3000"

OUTPUT.mkdir(parents=True, exist_ok=True)


def normalize(text):
    text = str(text).lower()
    text = re.sub(r"(?<=\d),(?=\d)", "", text)
    return " ".join(text.split())


def matches(text, pattern):
    return bool(re.search(pattern, normalize(text), re.I))


def percentage(value, total):
    return round(100 * value / total, 2) if total else None


def request(client, method, path, **kwargs):
    response = client.request(method, path, **kwargs)

    if response.status_code >= 400:
        raise RuntimeError(
            f"HTTP {response.status_code} on {path}"
        )

    return response.json()


def get_documents(client):
    names = []
    offset = 0

    while True:
        data = request(
            client,
            "GET",
            f"/api/knowledge?action=documents&offset={offset}",
        )

        items = data["documents"]

        names.extend(item["source"] for item in items)

        offset += len(items)

        if offset >= data["total_documents"] or not items:
            break

    return names


def evaluate(client, case, originals):
    row = {
        "id": case["id"],
        "question": case["question"],
        "unanswerable": case.get("unanswerable", False),
        "expected_source": case.get("source", ""),
        "execution_success": False,
        "retrieval_hit": None,
        "answer_match": None,
        "citation_supported": None,
        "correct_abstention": None,
        "passed": False,
        "latency_ms": None,
        "search_ms": None,
        "model": "",
        "status": "",
        "answer": "",
        "error": "",
    }

    payload = {"query": case["question"]}

    try:
        if not row["unanswerable"]:
            start = time.perf_counter()

            search = request(
                client,
                "POST",
                "/api/knowledge?action=search",
                json=payload,
            )

            row["search_ms"] = round(
                (time.perf_counter() - start) * 1000, 2
            )

            row["retrieval_hit"] = any(
                item["source"] == case["source"]
                and matches(item["content"], case["expected"])
                and normalize(case["topic"])
                in normalize(item["content"])
                for item in search["results"][:5]
            )

        start = time.perf_counter()

        result = request(
            client,
            "POST",
            "/api/knowledge?action=ask",
            json=payload,
        )

        row["latency_ms"] = round(
            (time.perf_counter() - start) * 1000, 2
        )

        row["answer"] = result["answer"]
        row["status"] = result["status"]
        row["model"] = result["model"]

        citations = result["citations"]

        if not isinstance(citations, list):
            raise ValueError("Invalid citation response")

        if row["unanswerable"]:
            row["correct_abstention"] = (
                result["status"] == "insufficient_evidence"
                and len(citations) == 0
                and normalize(result["answer"]) ==
                normalize(
                    "I could not find sufficient supporting "
                    "evidence in the available knowledge base."
                )
            )

            row["passed"] = row["correct_abstention"]

        else:
            row["answer_match"] = matches(
                result["answer"],
                case["expected"],
            )

            original = normalize(originals[case["source"]])

            row["citation_supported"] = any(
                citation["source"] == case["source"]
                and bool(normalize(citation["quote"]))
                and normalize(citation["quote"]) in original
                and matches(
                    citation["quote"],
                    case["expected"],
                )
                and normalize(case["topic"])
                in normalize(citation["quote"])
                for citation in citations
            )

            row["passed"] = all([
                row["retrieval_hit"],
                row["answer_match"],
                row["citation_supported"],
                result["status"] == "citations_verified",
            ])

        row["execution_success"] = True

    except (httpx.HTTPError, RuntimeError, ValueError,
            KeyError, TypeError) as exc:
        row["error"] = (
            str(exc) if isinstance(exc, RuntimeError)
            else type(exc).__name__
        )

    return row


def summarize(rows):
    positive = [r for r in rows if not r["unanswerable"]]
    negative = [r for r in rows if r["unanswerable"]]

    times = sorted(
        r["latency_ms"]
        for r in rows
        if r["execution_success"] and r["latency_ms"] is not None
    )

    return {
        "total_tests": len(rows),
        "passed": sum(r["passed"] for r in rows),
        "failed": sum(not r["passed"] for r in rows),
        "execution_reliability_pct": percentage(
            sum(r["execution_success"] for r in rows),
            len(rows),
        ),
        "retrieval_hit_at_5_pct": percentage(
            sum(r["retrieval_hit"] is True for r in positive),
            len(positive),
        ),
        "answer_match_pct": percentage(
            sum(r["answer_match"] is True for r in positive),
            len(positive),
        ),
        "citation_support_pct": percentage(
            sum(r["citation_supported"] is True for r in positive),
            len(positive),
        ),
        "correct_abstention_pct": percentage(
            sum(r["correct_abstention"] is True for r in negative),
            len(negative),
        ),
        "overall_pass_pct": percentage(
            sum(r["passed"] for r in rows),
            len(rows),
        ),
        "mean_latency_ms": (
            round(statistics.mean(times), 2) if times else None
        ),
        "median_latency_ms": (
            round(statistics.median(times), 2) if times else None
        ),
        "p95_latency_ms": (
            times[math.ceil(len(times) * 0.95) - 1]
            if times else None
        ),
    }


def main():
    print("=" * 65)
    print("NEXUS | AUTOMATED RAG EVALUATION")
    print("=" * 65)

    cases = json.loads(DATASET.read_text(encoding="utf-8-sig"))

    originals = {}

    for case in cases:
        if not case.get("unanswerable"):
            name = case["source"]
            originals[name] = (
                DOCUMENTS / name
            ).read_text(encoding="utf-8-sig")

    print(f"\nLoaded {len(cases)} evaluation questions.")

    email = input("NEXUS email: ").strip()
    password = getpass.getpass("NEXUS password: ")

    with httpx.Client(
        base_url=BASE_URL,
        headers={"Origin": BASE_URL},
        timeout=260,
        trust_env=False,
    ) as client:

        request(
            client,
            "POST",
            "/api/auth/login",
            json={"email": email, "password": password},
        )

        del password

        print("\nPASS: Authentication successful")

        documents = get_documents(client)

        missing = set(originals) - set(documents)

        if missing:
            raise SystemExit(
                "Upload these documents first: "
                + ", ".join(sorted(missing))
            )

        print("PASS: Demonstration documents found")

        if set(documents) - set(originals):
            print(
                "WARNING: Additional documents are indexed. "
                "Review unsupported-question results carefully."
            )

        rows = []

        for index, case in enumerate(cases, 1):
            print(f"\n[{index}/{len(cases)}] {case['id']}")
            print(case["question"])

            row = evaluate(client, case, originals)
            rows.append(row)

            print("Result:", "PASS" if row["passed"] else "FAIL")
            print("Latency:", row["latency_ms"], "ms")

            if row["error"]:
                print("Error:", row["error"])
            else:
                print("Answer:", row["answer"][:300])

    summary = summarize(rows)

    timestamp = datetime.now(timezone.utc)
    run_id = timestamp.strftime("%Y%m%d_%H%M%S_%f")

    report = {
        "run_id": run_id,
        "created_at": timestamp.isoformat(),
        "benchmark": "NEXUS Synthetic Policy QA v1",
        "indexed_document_count": len(documents),
        "summary": summary,
        "results": rows,
    }

    json_path = OUTPUT / f"rag_evaluation_{run_id}.json"
    csv_path = OUTPUT / f"rag_evaluation_{run_id}.csv"

    json_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=list(rows[0].keys()),
        )
        writer.writeheader()
        writer.writerows(rows)

    print("\n" + "=" * 65)
    print("NEXUS | EVALUATION SUMMARY")
    print("=" * 65)

    for key, value in summary.items():
        print(f"{key:32} {value}")

    print("\nJSON report:", json_path)
    print("CSV report:", csv_path)


if __name__ == "__main__":
    main()
