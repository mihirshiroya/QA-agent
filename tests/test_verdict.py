import pytest

from contracts.verdict import Event, Result, Status, summarize, verdict

ok = Event(assertion="a", expected="1", actual="1")
good = Result(events=(ok,))
bad = Result(events=(Event(assertion="a", expected="1", actual=None),))


@pytest.mark.parametrize(
    ("attempts", "expected"),
    [
        ([], Status.BLOCKED),
        ([good], Status.PASS),
        ([bad, good], Status.FLAKY),
        ([Result()], Status.ERROR),
        ([Result(events=(ok, ok))], Status.ERROR),
        ([good, bad], Status.FAIL),
        ([Result(events=(ok,), missing_baseline=True)], Status.REVIEW),
        ([Result(interruption="Cancelled")], Status.CANCELLED),
        ([Result(interruption="Skipped")], Status.SKIPPED),
    ],
)
def test_outcome(attempts: list[Result], expected: Status) -> None:
    assert verdict({"a"}, attempts) == expected


def test_metrics() -> None:
    empty = summarize({}, {})
    assert empty.status != Status.PASS and empty.verified is None
    assert verdict({"a", "b"}, [good]) == Status.ERROR
    frozen = {str(i): {str(i): {"a"}} if i < 8 else {} for i in range(10)}
    frozen["0"]["extra"] = {"a"}
    history = {str(i): [good if i < 5 else bad] for i in range(7)}
    history["extra"] = [good]
    report = summarize(frozen, history)
    assert report.status == Status.FAIL
    assert (report.planned, report.exercised, report.verified) == (80, 70, 50)
    assert summarize({"0": frozen["0"]}, {"0": [good]}).status != Status.PASS
