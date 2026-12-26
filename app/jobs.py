import os
from datetime import timedelta
from typing import Any

from celery import Celery
from django.db import transaction
from django.utils.timezone import now

from .models import Attempt, Outbox, Run, RunEvent, StepResult

queue = Celery("qa", broker="redis://127.0.0.1:6379/0")
queue.conf.update(
    task_ignore_result=True,
    task_publish_retry=False,
    broker_connection_timeout=2,
    beat_schedule={"dispatch": {"task": "qa.dispatch", "schedule": 5.0}},
)


def update(run: Run, state: str, message: str) -> None:
    run.status = state
    run.save(update_fields=["status"])
    Attempt.objects.filter(run=run, status__in=["Running", "Queued"]).update(
        status=state
    )
    RunEvent.objects.create(run=run, data={"status": state, "step": message})


@transaction.atomic
def claim(pk: int) -> int | None:
    run = Run.objects.select_for_update().get(pk=pk)
    if run.status != "Queued":
        return None
    if (
        not run.snapshot.get("case")
        or run.revision.project.origin != "http://127.0.0.1:18761"
    ):
        update(
            run,
            "Blocked",
            "No pinned case available or target not approved",
        )
        return None
    attempt = Attempt.objects.create(
        run=run, case_id=run.snapshot["case"], status="Running"
    )
    for case_id in run.snapshot.get("cases", [])[1:]:
        Attempt.objects.create(run=run, case_id=case_id, status="Queued")
    heartbeat(pk)
    update(run, "Running", "Starting fresh demo fixture")
    return int(attempt.pk)


def heartbeat(pk: int) -> None:
    Outbox.objects.filter(run_id=pk).update(lease=now() + timedelta(seconds=90))


@transaction.atomic
def finish(pk: int, status: str, message: str, steps: list[dict[str, Any]]) -> None:
    run = Run.objects.select_for_update().get(pk=pk)
    if run.status == "Running":
        if steps:
            attempt = Attempt.objects.get(run=run)
            StepResult.objects.bulk_create(
                [StepResult(attempt=attempt, data=s) for s in steps]
            )
        update(run, status, message)


def local_run(pk: int) -> None:
    from .local import perform

    perform(pk)


def execute(pk: int) -> None:
    if claim(pk) is None:
        return
    if os.getenv("QA_LOCAL_DEMO") != "1":
        finish(pk, "Blocked", "Staging disabled", [])
        return
    try:
        local_run(pk)
    except Exception:
        finish(pk, "Error", "Local execution interrupted", [])
        raise


def dispatch() -> None:
    for pk in Outbox.objects.filter(lease__lt=now(), run__status="Running").values_list(
        "run_id", flat=True
    ):
        with transaction.atomic():
            run = Run.objects.select_for_update().get(pk=pk)
            if (
                run.status == "Running"
                and Outbox.objects.filter(run=run, lease__lt=now()).exists()
            ):
                attempts = Attempt.objects.filter(run=run)
                if (
                    attempts.exists()
                    and not attempts.filter(status__in=["Queued", "Running"]).exists()
                ):
                    local_run(pk)
                else:
                    update(run, "Error", "Interrupted. Rerun with fresh fixture.")
    for row in Outbox.objects.filter(sent=False, run__status="Queued"):
        queue.send_task("qa.execute", args=[row.run.pk])
        Outbox.objects.filter(pk=row.pk).update(sent=True)


queue.task(name="qa.execute")(execute)
queue.task(name="qa.dispatch")(dispatch)


def cleanup() -> None:
    from .evidence import purge

    purge()


queue.task(name="qa.purge")(cleanup)
queue.conf.beat_schedule["purge"] = {"task": "qa.purge", "schedule": 3600.0}
