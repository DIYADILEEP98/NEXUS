"""Regression tests for NEXUS evidence relevance."""

from types import SimpleNamespace

from app.rag.relevance import (
    leave_notice,
    select_notice,
    supports_notice,
)


QUESTION = (
    "How many days in advance must leave requests be submitted?"
)

TRAVEL = (
    "Employees must submit travel authorization requests "
    "at least seven working days before departure."
)

LEAVE = (
    "Leave requests must be submitted at least "
    "14 days before the proposed start date."
)


def test_identify_leave_question():
    assert leave_notice(QUESTION)


def test_reject_travel_evidence():
    assert not supports_notice(TRAVEL)


def test_accept_leave_evidence():
    assert supports_notice(LEAVE)


def test_no_hardcoded_answer():
    text = (
        "Leave requests must be submitted at least "
        "21 days before the proposed start date."
    )

    assert supports_notice(text)


def test_filter_incorrect_source():
    travel = SimpleNamespace(content=TRAVEL)
    leave = SimpleNamespace(content=LEAVE)

    result = select_notice(QUESTION, [travel, leave])

    assert result == [leave]


def test_no_relevant_evidence():
    travel = SimpleNamespace(content=TRAVEL)

    result = select_notice(QUESTION, [travel])

    assert result == []


def test_financial_question_unaffected():
    assert not leave_notice(
        "What is the monthly marketing budget?"
    )


def test_travel_question_unaffected():
    assert not leave_notice(
        "How many days in advance must travel requests be submitted?"
    )


def test_separate_sentences_rejected():
    text = (
        "Leave requests require approval. "
        "Travel forms must be submitted seven days before departure."
    )

    assert not supports_notice(text)
