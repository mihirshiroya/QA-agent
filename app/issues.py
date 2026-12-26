from hashlib import sha256

from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from .models import Attempt, AuditEvent, Finding, Issue, Membership, Run
from .reports import report_data

TRANSITIONS = {
    "Open": ["In progress", "Dismissed"],
    "In progress": ["Ready for retest", "Dismissed"],
    "Ready for retest": ["Verified", "In progress", "Dismissed"],
    "Verified": ["Open"],
    "Dismissed": ["Open"],
}


def fingerprint(attempt: Attempt, category: str) -> str:
    case = attempt.case
    parts = [
        case.criterion.revision.project.pk,
        case.criterion.key,
        case.assertion_id,
        category,
    ]
    return sha256(str(parts).encode()).hexdigest()


@login_required
@transaction.atomic
def issues(request: HttpRequest, pk: int) -> HttpResponse:
    member = get_object_or_404(Membership, user=request.user, project_id=pk)
    attempts = Attempt.objects.filter(
        run__revision__project=member.project, status="Fail"
    )
    findings = Finding.objects.filter(
        issue__attempt__run__revision__project=member.project
    )
    if request.method == "POST":
        if member.role == "viewer":
            return HttpResponse(status=403)
        reason = request.POST.get("reason", "").strip()
        if "attempt" in request.POST:
            attempt = get_object_or_404(attempts, pk=request.POST["attempt"])
            category = request.POST.get("category", "unknown")
            severity = request.POST.get("severity", "medium")
            if category not in {
                "product",
                "test",
                "data",
                "unknown",
            } or severity not in {"high", "medium", "low"}:
                return HttpResponse(status=400)
            key = fingerprint(attempt, category)
            if request.POST.get("match"):
                finding = get_object_or_404(
                    findings, pk=request.POST["match"], fingerprint=key
                )
            else:
                finding = Finding.objects.create(
                    issue=Issue.objects.create(attempt=attempt),
                    fingerprint=key,
                    category=category,
                    severity=severity,
                    owner=member.user,
                )
            finding.failures.add(attempt)
            action = f"Linked failure #{attempt.pk}"
        else:
            finding = get_object_or_404(
                findings.select_for_update(), pk=request.POST.get("finding")
            )
            issue = finding.issue
            state = request.POST.get("state", "")
            if state not in TRANSITIONS[issue.status] or (
                state == "Dismissed" and not reason
            ):
                return HttpResponse(status=409)
            if state == "Verified":
                original = issue.attempt
                rerun = get_object_or_404(
                    Run,
                    pk=request.POST.get("rerun"),
                    revision=original.run.revision,
                    snapshot__parent=original.run.pk,
                    status="Pass",
                )
                if (
                    not Attempt.objects.filter(
                        run=rerun, case=original.case, status="Pass"
                    ).exists()
                    or report_data(rerun)["coverage"]["verified"] != 100
                ):
                    return HttpResponse(status=409)
                reason = f"Verified by run {rerun.pk}"
            issue.status = state
            issue.save()
            action = state + " " + reason
        AuditEvent.objects.create(
            project=member.project,
            user=member.user,
            action=f"Issue {finding.pk}: {action}",
        )
        return redirect("issues", pk=pk)
    return render(
        request,
        "issues.html",
        dict(
            member=member,
            failures=attempts,
            rows=[(f, TRANSITIONS[f.issue.status]) for f in findings],
        ),
    )
