import json
from pathlib import Path

from django.db import transaction

from .models import (
    Attempt,
    CaseRevision,
    Criterion,
    Project,
    RequirementRevision,
    Run,
    StepResult,
)


@transaction.atomic
def import_demo(project: Project) -> None:
    rev = RequirementRevision.objects.create(
        project=project, text="Keep one notebook after reload"
    )
    criterion = Criterion.objects.create(
        revision=rev, key="cart", expected="Notebook × 1 before and after reload"
    )
    for name in ("first", "B", "C", "killed"):
        data = json.loads(Path(f"docs/results/{name}.json").read_text())
        case = CaseRevision.objects.create(
            criterion=criterion,
            assertion_id="cart-persistence",
            plan=["add", "reload"],
            script_hash=data["script_hash"],
            compiler_version="manual-v1",
        )
        run = Run.objects.create(
            revision=rev,
            status=data["status"],
            snapshot={
                "criteria": [criterion.pk],
                "build": data["build"],
                "fixture_version": "store-v1",
                "browser_image_digest": None,
                "browser": "host Chromium",
            },
        )
        attempt = Attempt.objects.create(run=run, case=case, status=run.status)
        StepResult.objects.bulk_create(
            [StepResult(attempt=attempt, data=s) for s in data["steps"]]
        )
