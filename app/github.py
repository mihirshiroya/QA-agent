import os
import re
import time
from pathlib import Path
from urllib.parse import quote

import httpx
import jwt
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from .models import Membership, Selection


def lookup(installation: int, repository: str, branch: str) -> tuple[list[str], str]:
    now = int(time.time())
    signed = jwt.encode(
        {"iat": now - 60, "exp": now + 480, "iss": os.environ["QA_GITHUB_APP_ID"]},
        Path(os.environ["QA_GITHUB_KEY_PATH"]).read_bytes(),
        algorithm="RS256",
    )
    with httpx.Client(
        base_url="https://api.github.com", timeout=8, follow_redirects=False
    ) as client:
        token = (
            client.post(
                f"/app/installations/{installation}/access_tokens",
                headers={"Authorization": "Bearer " + signed},
                json={"permissions": {"contents": "read"}},
            )
            .raise_for_status()
            .json()["token"]
        )
        client.headers["Authorization"] = "Bearer " + token
        try:
            repos = [
                r["full_name"]
                for r in client.get("/installation/repositories?per_page=100")
                .raise_for_status()
                .json()["repositories"]
            ]
            if not repository:
                return repos, ""
            if repository not in repos or not branch or branch in {".", ".."}:
                raise ValueError
            sha = (
                client.get(f"/repos/{repository}/branches/{quote(branch, safe='')}")
                .raise_for_status()
                .json()["commit"]["sha"]
            )
            if not re.fullmatch("[a-f0-9]{40}", sha):
                raise ValueError
            return repos, str(sha)
        finally:
            client.delete("/installation/token")


@login_required
def repository(request: HttpRequest, pk: int) -> HttpResponse:
    member = get_object_or_404(
        Membership, user=request.user, project_id=pk, role="owner"
    )
    rows = Selection.objects.filter(project=member.project)
    repos: list[str] = []
    if request.method == "POST":
        if "disconnect" in request.POST:
            rows.delete()
            return redirect("repository", pk=pk)
        repo = request.POST.get("repo", "")
        branch = request.POST.get("branch", "")
        try:
            installation = int(os.environ[f"QA_GITHUB_INSTALLATION_{pk}"])
            repos, sha = lookup(installation, repo, branch)
        except (KeyError, ValueError, httpx.HTTPError, OSError, jwt.PyJWTError):
            return HttpResponse(
                "GitHub App unavailable or selection invalid", status=502
            )
        if sha:
            Selection.objects.update_or_create(
                project=member.project,
                defaults=dict(repository=repo, branch=branch, sha=sha),
            )
    return render(request, "repository.html", dict(selection=rows.first(), repos=repos))
