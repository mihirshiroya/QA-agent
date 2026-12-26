from pathlib import Path
from typing import TYPE_CHECKING

import django_htmx
from django import forms
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.db import transaction
from django.http import (
    HttpRequest,
    HttpResponse,
    HttpResponseBadRequest,
    HttpResponseForbidden,
)
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import path
from django.utils.timezone import now
from django.views.static import serve

from agent.criteria import split

from .designer import designer
from .evidence import download, link
from .github import repository
from .issues import issues
from .models import Artifact, Membership, Project
from .reports import api_report, report_data
from .runs import routes
from .visual import review

if TYPE_CHECKING:
    BaseSetup = forms.ModelForm[Project]
else:
    BaseSetup = forms.ModelForm


class Setup(BaseSetup):
    class Meta:
        model = Project
        fields = ["origin", "fixture_ref", "secret_ref"]

    def clean_origin(self) -> str:
        origin = str(self.cleaned_data["origin"]).rstrip("/")
        if origin != "http://127.0.0.1:18761":
            raise forms.ValidationError("Only the local demo origin is verified.")
        return origin


@login_required
@transaction.atomic
def home(request: HttpRequest) -> HttpResponse:
    form = Setup(request.POST if request.method == "POST" else None)
    if form.is_valid():
        project = form.save()
        Membership.objects.create(project=project, user=request.user, role="owner")
        return redirect("project", pk=project.pk)
    return render(
        request,
        "home.html",
        {
            "form": form,
            "projects": Project.objects.filter(membership__user=request.user),
        },
    )


@login_required
def detail(request: HttpRequest, pk: int) -> HttpResponse:
    member = get_object_or_404(Membership, project_id=pk, user=request.user)
    if request.method == "POST":
        if member.role != "owner":
            return HttpResponseForbidden()
        role = request.POST.get("role")
        if role not in ("editor", "viewer") or str(request.user.pk) == request.POST.get(
            "user"
        ):
            return HttpResponseBadRequest()
        from django.contrib.auth.models import User

        user = get_object_or_404(User, username=request.POST.get("user"))
        if user == request.user:
            return HttpResponseBadRequest()
        Membership.objects.update_or_create(
            project=member.project, user=user, defaults={"role": role}
        )
    return render(request, "project.html", {"member": member})


urlpatterns = [
    path("", home),
    path("accounts/login/", LoginView.as_view()),
    path("projects/<int:pk>/", detail, name="project"),
]


@login_required
@transaction.atomic
def history(request: HttpRequest, pk: int) -> HttpResponse:
    from .history import import_demo
    from .models import Criterion, RequirementRevision, Run

    member = get_object_or_404(Membership, user=request.user, project_id=pk)
    if request.method == "POST":
        if member.role not in ("owner", "editor"):
            return HttpResponseForbidden()
        if "demo" in request.POST:
            import_demo(member.project)
        else:
            text = request.POST.get("text", "").strip()
            expected = request.POST.get("expected", "")
            try:
                lines = split(text, expected)
            except ValueError as exc:
                return HttpResponseBadRequest(str(exc))
            rev = RequirementRevision.objects.create(project=member.project, text=text)
            for line in lines:
                Criterion.objects.create(
                    revision=rev, key=line.key, expected=line.expected
                )
        return redirect("history", pk=pk)
    latest = RequirementRevision.objects.filter(project_id=pk).last()
    return render(
        request,
        "history.html",
        {
            "runs": Run.objects.filter(revision__project_id=pk).order_by("-id"),
            "latest": latest,
            "expectations": "\n".join(
                Criterion.objects.filter(revision=latest)
                .order_by("pk")
                .values_list("expected", flat=True)
            ),
            "member": member,
        },
    )


@login_required
def report(request: HttpRequest, pk: int) -> HttpResponse:
    from .models import Run

    run = get_object_or_404(
        Run, pk=pk, revision__project__membership__user=request.user
    )
    items = [
        (
            item.object_key.split("/")[-1],
            link(item, request.user.pk or 0) if item.expires > now() else "",
        )
        for item in Artifact.objects.filter(attempt__run=run)
    ]
    return render(
        request, "report.html", {"run": run, "items": items, "report": report_data(run)}
    )


urlpatterns.extend(
    [
        path("projects/<int:pk>/history/", history, name="history"),
        path("runs/<int:pk>/", report, name="report"),
    ]
)
urlpatterns.extend(routes)
urlpatterns.append(
    path(
        "htmx.js",
        serve,
        {
            "path": "htmx-2.min.js",
            "document_root": str(
                Path(django_htmx.__file__).parent / "static/django_htmx"
            ),
        },
    )
)
urlpatterns.append(path("evidence/<str:token>", download))
urlpatterns.append(path("runs/<int:pk>/designer/", designer))
urlpatterns.append(path("api/runs/<int:pk>/report", api_report))
urlpatterns.append(path("runs/<int:pk>/visual/", review, name="visual"))
urlpatterns.extend(
    [
        path("projects/<int:pk>/issues/", issues, name="issues"),
        path("projects/<int:pk>/repository/", repository, name="repository"),
    ]
)
