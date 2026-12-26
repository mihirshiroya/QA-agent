from argparse import ArgumentParser
from time import monotonic, sleep
from typing import Any
from uuid import uuid4

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.test import Client

from app.jobs import execute
from app.models import Membership, Project


class Command(BaseCommand):
    help = "Run a new, local seeded notebook project through Django."

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("--user")
        parser.add_argument("--queued", action="store_true")

    def handle(self, *args: Any, **options: Any) -> None:
        if options["user"]:
            owner = User.objects.get(username=options["user"], is_active=True)
        else:
            owner = User.objects.create_user(
                username="fixture-" + uuid4().hex, password=None
            )
        client = Client(HTTP_HOST="localhost")
        client.force_login(owner)
        project = Project.objects.create(
            origin="http://127.0.0.1:18761", fixture_ref="local", secret_ref="unused"
        )
        Membership.objects.create(project=project, user=owner, role="owner")
        client.post(
            f"/projects/{project.pk}/history/",
            {"text": "Keep one notebook after reload", "expected": "One notebook"},
        )
        pk = client.post(
            f"/api/projects/{project.pk}/runs", {"key": uuid4().hex}
        ).json()["id"]
        if not options["queued"]:
            execute(pk)
        deadline = monotonic() + 90
        while True:
            report = client.get(f"/api/runs/{pk}/report").json()
            if report["status"] not in {"Queued", "Running"}:
                break
            if monotonic() > deadline:
                raise CommandError("Worker timed out")
            sleep(1)
        client.logout()
        self.stdout.write(f"Run #{pk} {report['status']} {report['coverage']}")
        if report["coverage"]["verified"] != 100:
            raise CommandError("Demo did not verify every assertion")
