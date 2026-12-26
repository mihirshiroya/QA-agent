import json
from importlib.metadata import version
from io import BytesIO
from zipfile import ZipFile

from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render

from agent.planner import Plan, compile_case

from .models import CaseRevision, Run, RunEvent


@login_required
def designer(request: HttpRequest, pk: int) -> HttpResponse:
    run = get_object_or_404(
        Run, pk=pk, revision__project__membership__user=request.user
    )
    case = CaseRevision.objects.filter(
        pk=run.snapshot.get("case"),
        criterion__revision=run.revision,
        compiler_version="demo-v1",
    ).first()
    source = ""
    if case:
        source, digest = compile_case(Plan.model_validate_json(json.dumps(case.plan)))
        if digest != case.script_hash:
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
            run=run, case=case, source=source, events=RunEvent.objects.filter(run=run)
        ),
    )
