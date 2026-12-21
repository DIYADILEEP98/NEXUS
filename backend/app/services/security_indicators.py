"""Explainable monitoring rules for one fixed 15-minute window."""

from dataclasses import asdict, dataclass
from typing import Literal

WINDOW_MINUTES = 15


@dataclass(frozen=True)
class Counts:
    successful_logins: int
    failed_logins: int
    rate_limit_events: int
    system_errors: int

    def __post_init__(self):
        if any(type(n) is not int or n < 0 for n in asdict(self).values()):
            raise ValueError("Event counts must be non-negative integers.")


@dataclass(frozen=True)
class Signal:
    code: str
    label: str
    level: Literal["review", "priority"]
    observed: int
    threshold: int
    next_step: str


def evaluate(counts: Counts) -> list[Signal]:
    """Evaluate each signal once. Never interpret a count as a confirmed incident."""
    signals = []
    attempts = counts.failed_logins + counts.successful_logins
    if counts.system_errors >= 3:
        signals.append(
            Signal(
                "server_errors",
                "Server errors",
                "priority",
                counts.system_errors,
                3,
                "Check request IDs and recent deployments before retrying failed work.",
            )
        )
    if counts.failed_logins >= 5 and 2 * counts.failed_logins >= attempts:
        signals.append(
            Signal(
                "login_failures",
                "Failed sign-ins",
                "review",
                counts.failed_logins,
                5,
                "Check authentication service health and the affected accounts.",
            )
        )
    if counts.rate_limit_events >= 5:
        signals.append(
            Signal(
                "rate_limits",
                "Rate limits",
                "review",
                counts.rate_limit_events,
                5,
                "Check client retry intervals and compare them with normal traffic.",
            )
        )
    return signals
