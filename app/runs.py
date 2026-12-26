from collections import Counter
from uuid import uuid4

from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import path
from django.utils.timezone import now

from .jobs import update
from .local import prepare
from .models import (
    CaseRevision,
    Criterion,
    Membership,
    Outbox,
    Project,
    RequirementRevision,
    Run,
    RunEvent,
    Selection,
)


@login_required
@transaction.atomic
def api(request: HttpRequest, pk: int, action: str = "detail") -> HttpResponse:
    write = action in {"cancel", "rerun", "create"}
    if request.method != ("POST" if write else "GET"):
        return HttpResponse(status=405)
    if action == "create":
        project_id = pk
    else:
        run = get_object_or_404(
            Run.objects.select_for_update() if write else Run.objects.all(),
            pk=pk,
            revision__project__membership__user=request.user,
        )
        project_id = run.revision.project.pk
    member = get_object_or_404(Membership, user=request.user, project_id=project_id)
    if write and member.role == "viewer":
        return HttpResponse(status=403)
    if action in {"create", "rerun"}:
        key = request.headers.get("Idempotency-Key") or request.POST.get("key", "")
        if not key or len(key) > 128:
            return HttpResponse(status=400)
        project = Project.objects.select_for_update().get(pk=project_id)
        existing = Outbox.objects.filter(project=project, key=key).first()
        if existing:
            return JsonResponse({"id": existing.run.pk}, status=202)
        rev = (
            RequirementRevision.objects.filter(project=project).last()
            if action == "create"
            else run.revision
        )
        if not rev:
            return HttpResponse(status=409)
        case = (
            CaseRevision.objects.filter(
                pk=run.snapshot.get("case"), criterion__revision=rev
            ).first()
            if action == "rerun"
            else prepare(rev, str(uuid4()))
        )
        snapshot = {
            "case": case.pk if case else None,
            "criteria": list(
                Criterion.objects.filter(revision=rev).values_list("pk", flat=True)
            ),
            "fixture_version": "store-v1",
            "model": "fixture-v1",
            "prompt": "cart-v1",
            "fixture": str(uuid4()),
            "build": "local",
            "browser_image_digest": None,
        }
        if action == "rerun":
            snapshot = {
                **run.snapshot,
                "case": run.snapshot.get("case") or (case.pk if case else None),
                "fixture": str(uuid4()),
                "parent": pk,
                "build": "local",
            }
        snapshot["selected_commit"] = (
            Selection.objects.filter(project=project)
            .values("repository", "branch", "sha")
            .first()
        )
        run = Run.objects.create(revision=rev, status="Queued", snapshot=snapshot)
        Outbox.objects.create(project=project, key=key, run=run)
        update(run, "Queued", "Waiting for worker")
        return JsonResponse({"id": run.pk}, status=202)
    if action == "events":
        after = request.GET.get("after", "0")
        if not after.isdigit() or len(after) > 18:
            return HttpResponse(status=400)
        return JsonResponse(
            {
                "events": list(
                    RunEvent.objects.filter(run=run, id__gt=int(after))
                    .order_by("id")
                    .values("id", "data")[:100]
                )
            }
        )
    if action == "cancel" and run.status in {"Queued", "Running"}:
        update(run, "Cancelled", "Cancelled by user")
    return JsonResponse({"id": run.pk, "status": run.status, "snapshot": run.snapshot})


@login_required
def board(request: HttpRequest, pk: int) -> HttpResponse:
    member = get_object_or_404(Membership, project_id=pk, user=request.user)
    runs = Run.objects.filter(revision__project_id=pk).order_by("-id")
    if build := request.GET.get("build"):
        runs = runs.filter(snapshot__build=build)
    rows = []
    for run in runs[:30]:
        event = RunEvent.objects.filter(run=run).last()
        end = (
            event.created
            if event and run.status not in {"Queued", "Running"}
            else now()
        )
        rows.append((run, event, int((end - run.created).total_seconds())))
    return render(
        request,
        "board.html",
        dict(
            rows=rows,
            counts=dict(Counter(row[0].status for row in rows)),
            member=member,
            key=uuid4(),
        ),
    )


routes = [
    path("api/projects/<int:pk>/runs", api, {"action": "create"}),
    path("api/runs/<int:pk>", api),
    path("projects/<int:pk>/board/", board),
]
routes.extend(
    path("api/runs/<int:pk>/" + a, api, {"action": a})
    for a in ("cancel", "rerun", "events")
)
