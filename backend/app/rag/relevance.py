"""Question-specific evidence filtering for NEXUS RAG."""

import re


LEAVE = re.compile(
    r"\b(?:leave|time[- ]off)\s+(?:requests?|applications?)\b",
    re.I,
)

NOTICE = re.compile(
    r"\b(?:advance|notice|before|how (?:many days|early|far ahead))\b",
    re.I,
)

DEADLINE = re.compile(
    r"\b(?:submit\w*|file\w*|apply)\b.{0,80}?"
    r"\b(?:\d+|[a-z-]+)\s+(?:(?:working|calendar|business)\s+)?"
    r"days?\s+(?:before|in advance|prior to)\b",
    re.I,
)


def leave_notice(question):
    """Identify questions about leave submission deadlines."""

    return bool(
        LEAVE.search(question)
        and NOTICE.search(question)
        and not re.search(
            r"\b(?:travel|flight|visa|hotel)\b",
            question,
            re.I,
        )
    )


def supports_notice(text):
    """Check for leave and deadline evidence in one sentence."""

    normalized = " ".join(text.split())

    for sentence in re.split(r"[.!?;]", normalized):

        if LEAVE.search(sentence) and DEADLINE.search(sentence):
            return True

    return False


def select_notice(question, sources):
    """Filter irrelevant passages and prefer matching terminology."""

    relevant = [
        source
        for source in sources
        if supports_notice(source.content)
    ]

    match = LEAVE.search(question)

    if not match:
        return relevant

    phrase = match.group().lower().rstrip("s")

    return sorted(
        relevant,
        key=lambda source: phrase not in
        " ".join(source.content.lower().split()),
    )
