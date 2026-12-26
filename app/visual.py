from base64 import b64encode

from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.timezone import now

from runner.visual import THRESHOLD, compare

from .evidence import read
from .models import Artifact, AuditEvent, Baseline, Membership, Project


@login_required
@transaction.atomic
def review(request: HttpRequest, pk: int) -> HttpResponse:
    item = get_object_or_404(
        Artifact,
        attempt__run_id=pk,
        attempt__run__revision__project__membership__user=request.user,
        object_key__endswith="/candidate.png",
    )
    case = item.attempt.case
    project = Project.objects.select_for_update().get(
        pk=case.criterion.revision.project.pk
    )
    owner = Membership.objects.filter(
        project=project, user=request.user, role="owner"
    ).exists()
    bases = Baseline.objects.filter(
        case__criterion__revision__project=project, case__assertion_id=case.assertion_id
    )
    if item.expires <= now() and not bases.filter(artifact=item).exists():
        return HttpResponse(status=410)
    if request.method == "POST":
        if not owner:
            return HttpResponse(status=403)
        if request.POST.get("digest") != item.digest:
            return HttpResponse(status=409)
        bases.delete()
        Baseline.objects.create(case=case, artifact=item)
        AuditEvent.objects.create(
            project=project,
            user=request.user,
            action=f"Approved visual #{pk} {item.digest}",
        )
        return redirect("visual", pk=pk)
    baseline = bases.last()
    candidate = read(item)
    images = {"Candidate": candidate}
    score = None
    status = "Needs review"
    if baseline:
        before = read(baseline.artifact)
        score, delta = compare(before, candidate)
        images = {"Baseline": before, "Candidate": candidate, "Difference": delta}
        if score < THRESHOLD:
            status = "Matches baseline"
    return render(
        request,
        "visual.html",
        dict(
            images={k: b64encode(v).decode() for k, v in images.items()},
            status=status,
            score=score,
            digest=item.digest,
            owner=owner,
            history=AuditEvent.objects.filter(
                project=project, action__startswith="Approved visual"
            ).order_by("-id"),
        ),
    )
