from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class Status(StrEnum):
    FAIL = "Fail"
    ERROR = "Error"
    BLOCKED = "Blocked"
    FLAKY = "Flaky"
    REVIEW = "Needs review"
    CANCELLED = "Cancelled"
    SKIPPED = "Skipped"
    PASS = "Pass"


class V1(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    version: Literal[1] = 1


class Job(V1):
    id: UUID
    project: UUID
    test: Literal["cart-persistence"]
    expires: int


class Event(V1):
    assertion: str = Field(min_length=1)
    expected: str
    actual: str | None

    @property
    def status(self) -> Status:
        return Status.PASS if self.expected == self.actual else Status.FAIL


class Result(V1):
    events: tuple[Event, ...] = ()
    interruption: Literal["Error", "Blocked", "Cancelled", "Skipped"] | None = None
    missing_baseline: bool = False


def worst(states: list[Status]) -> Status:
    return min(states, key=list(Status).index, default=Status.BLOCKED)


def verdict(required: set[str], attempts: list[Result]) -> Status:
    if not required:
        return Status.BLOCKED
    outcomes = []
    for attempt in attempts:
        ids = [e.assertion for e in attempt.events]
        checks = [e.status for e in attempt.events if e.assertion in required]
        if attempt.interruption:
            checks.append(Status(attempt.interruption))
        elif set(ids) != required or len(ids) != len(required):
            checks.append(Status.ERROR)
        if attempt.missing_baseline:
            checks.append(Status.REVIEW)
        outcomes.append(worst(checks))
    if outcomes and outcomes[-1] == Status.PASS and Status.FAIL in outcomes:
        return Status.FLAKY
    return worst(outcomes)


class Summary(V1):
    status: Status
    counts: dict[Status, int]
    planned: float | None
    exercised: float | None
    verified: float | None


def summarize(
    frozen: dict[str, dict[str, set[str]]], history: dict[str, list[Result]]
) -> Summary:
    """Map criterion -> globally unique case -> required assertions."""
    states = []
    planned = exercised = 0
    for cases in frozen.values():
        planned += int(any(cases.values()))
        exercised += int(
            any(
                e.assertion in ids
                for case, ids in cases.items()
                for a in history.get(case, [])
                for e in a.events
            )
        )
        states.append(
            worst([verdict(ids, history.get(case, [])) for case, ids in cases.items()])
        )

    def percent(n: int) -> float | None:
        return 100 * n / len(states) if states else None

    return Summary(
        status=worst(states),
        counts={s: states.count(s) for s in Status},
        planned=percent(planned),
        exercised=percent(exercised),
        verified=percent(states.count(Status.PASS)),
    )
