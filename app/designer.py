import json
from importlib.metadata import version
from io import BytesIO
from zipfile import ZipFile

from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render

from agent.planner import Blocked, compile_case

from .local import load_plan
from .models import CaseRevision, Run, RunEvent


@login_required
def designer(request: HttpRequest, pk: int) -> HttpResponse:
    run = get_object_or_404(
        Run, pk=pk, revision__project__membership__user=request.user
    )
    cases = CaseRevision.objects.filter(
        pk__in=run.snapshot.get("cases", [run.snapshot.get("case")]),
        criterion__revision=run.revision,
        compiler_version__in=["demo-v1", "workflow-v2"],
    ).order_by("pk")
    case = (
        get_object_or_404(cases, pk=request.GET["case"])
        if "case" in request.GET
        else cases.first()
    )
    source = ""
    if case:
        try:
            source, _ = compile_case(load_plan(case))
        except Blocked:
            return HttpResponse("Script version unavailable", status=409)
        if request.GET.get("export"):
            buffer = BytesIO()
            with ZipFile(buffer, "w") as archive:
                archive.writestr("case.py", source)
                archive.writestr("fixture.json", json.dumps(case.plan))
                archive.writestr(
                    "requirements.txt", "playwright==" + version("playwright") + "\n"
                )
            return HttpResponse(
                buffer.getvalue(),
                content_type="application/zip",
                headers={"Content-Disposition": "attachment; filename=case.zip"},
            )
    return render(
        request,
        "designer.html",
        dict(
            run=run,
            cases=cases,
            case=case,
            source=source,
            events=RunEvent.objects.filter(run=run),
        ),
    )
