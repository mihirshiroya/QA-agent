from typing import TYPE_CHECKING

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

from .models import Membership, Project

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
