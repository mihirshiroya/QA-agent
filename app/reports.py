from collections.abc import Callable
from typing import Any, Literal

from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET
from pydantic import BaseModel, ConfigDict, Field

from .models import (
    Artifact,
    Attempt,
    CaseRevision,
    Criterion,
    Run,
    RunEvent,
    StepResult,
)


class Diagnosis(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: Literal["product", "test", "data", "infrastructure", "unknown"]
    citations: list[int] = Field(min_length=1)
    cause: str
    check: str
    uncertainty: str


def diagnose(
    status: str,
    failed: list[int],
    provider: Callable[[dict[str, Any]], object] | None = None,
) -> dict[str, Any]:
    if provider and failed:
        try:
            reply = Diagnosis.model_validate(
                provider({"status": status, "failed": failed.copy()})
            )
            if set(reply.citations) <= set(failed):
                return reply.model_dump()
        except (ValueError, TimeoutError, ConnectionError):
            pass
    return dict(
        category="unknown",
        citations=failed,
        cause="Assertion mismatch" if failed else "No confirmed cause",
        check="Compare the recorded values" if failed else "Review the event timeline",
        uncertainty="Root cause unverified",
    )


def report_data(run: Run) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    failed: list[int] = []
    for criterion in Criterion.objects.filter(
        pk__in=run.snapshot["criteria"], revision=run.revision
    ):
        attempts = Attempt.objects.filter(run=run, case__criterion=criterion)
        steps = [
            dict(id=s.pk, **s.data)
            for s in StepResult.objects.filter(attempt__in=attempts).order_by("pk")
        ]
        failed.extend(s["id"] for s in steps if not s["passed"])
        cases = CaseRevision.objects.filter(
            criterion=criterion,
            pk__in=run.snapshot.get("cases", [run.snapshot.get("case")]),
        ).exclude(compiler_version="pending")
        planned = (
            attempts.exclude(case__compiler_version="pending").exists()
            or cases.exists()
        )
        case = cases.first()
        if case and case.compiler_version == "workflow-v2":
            checks = [
                (i, op["target"], op["expected"])
                for i, op in enumerate(case.plan["steps"])
                if "expected" in op
            ]
            verified = (
                bool(checks)
                and attempts.filter(status="Pass").exists()
                and checks == [(s["index"], s["target"], s["expected"]) for s in steps]
                and all(s["passed"] and s["expected"] == s["actual"] for s in steps)
            )
        else:
            verified = (
                run.status == "Pass"
                and len(steps) == 4
                and {
                    (s["phase"], s["target"])
                    for s in steps
                    if s["passed"] and s["actual"] == s["expected"]
                }
                == {
                    (phase, target)
                    for phase in ("add", "reload")
                    for target in ("product", "Quantity")
                }
            )
        rows.append(
            dict(
                key=criterion.key,
                expected=criterion.expected,
                steps=steps,
                planned=planned,
                exercised=bool(steps),
                verified=verified,
            )
        )
    rows.sort(key=lambda r: (r["verified"], r["exercised"]))
    coverage = {
        key: sum(r[key] for r in rows) * 100 / len(rows) if rows else None
        for key in ("planned", "exercised", "verified")
    }
    return dict(
        version=1,
        id=run.pk,
        status=run.status,
        build=run.snapshot["build"],
        created=run.created,
        criteria=rows,
        coverage=coverage,
        diagnosis=diagnose(run.status, failed),
        history=list(
            Run.objects.filter(revision=run.revision, pk__lte=run.pk)
            .order_by("-pk")
            .values("id", "status")[:10]
        ),
        events=list(
            RunEvent.objects.filter(run=run).order_by("id").values("created", "data")
        ),
        evidence=list(
            Artifact.objects.filter(attempt__run=run).values("id", "expires", "digest")
        ),
    )


@login_required
@require_GET
def api_report(request: HttpRequest, pk: int) -> JsonResponse:
    run = get_object_or_404(
        Run, pk=pk, revision__project__membership__user=request.user
    )
    return JsonResponse(report_data(run))
