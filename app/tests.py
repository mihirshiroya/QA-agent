from django.contrib.auth.models import User
from django.test import TestCase

from .models import Membership, Project


class Access(TestCase):
    def setUp(self) -> None:
        self.owner = User.objects.create(username="owner")
        self.client.force_login(self.owner)
        data = {
            "origin": "http://127.0.0.1:18761",
            "fixture_ref": "fixture",
            "secret_ref": "alias",
        }
        self.client.post("/", data)
        self.project = Project.objects.get()
        self.url = f"/projects/{self.project.pk}/"
        self.client.post("/", dict(data, origin="https://example.org"))
        self.assertEqual(Project.objects.count(), 1)

    def test_roles(self) -> None:
        for role in ["editor", "viewer", "outsider"]:
            user = User.objects.create(username=role)
            self.client.force_login(self.owner)
            if role != "outsider":
                self.assertEqual(
                    self.client.post(
                        self.url, {"user": role, "role": role}
                    ).status_code,
                    200,
                )
            self.client.force_login(user)
            self.assertEqual(
                self.client.get(self.url).status_code,
                404 if role == "outsider" else 200,
            )
            self.assertEqual(
                self.client.post(
                    self.url, {"user": "owner", "role": "viewer"}
                ).status_code,
                404 if role == "outsider" else 403,
            )
        self.assertEqual(Membership.objects.get(user=self.owner).role, "owner")

    def test_history(self) -> None:
        from .models import Run

        url = self.url + "history/"
        self.client.post(url, {"demo": "yes"})
        self.assertEqual(Run.objects.count(), 4)
        report = f"/runs/{Run.objects.get(status='Fail').pk}/"
        original = self.client.get(report)
        self.assertContains(original, "Notebook")
        self.client.post(url, {"text": "Changed", "expected": "Two"})
        self.assertContains(self.client.get(url), "Changed")
        self.assertEqual(original.content, self.client.get(report).content)
        self.client.force_login(User.objects.create(username="other"))
        self.assertEqual(self.client.get(report).status_code, 404)

    def test_jobs(self) -> None:
        from django.utils.timezone import now

        from .jobs import claim, dispatch, execute
        from .models import Attempt, Outbox, Run

        self.client.post(self.url + "history/", {"demo": "yes"})
        url = f"/api/projects/{self.project.pk}/runs"
        pk = self.client.post(url, {"key": "one"}).json()["id"]
        self.assertEqual(self.client.post(url, {"key": "one"}).json()["id"], pk)
        self.assertContains(self.client.get(self.url + "board/"), "Queued")
        self.assertIsNotNone(claim(pk))
        execute(pk)
        self.assertEqual(Attempt.objects.filter(run_id=pk).count(), 1)
        Outbox.objects.filter(run_id=pk).update(lease=now())
        dispatch()
        self.assertEqual(Run.objects.get(pk=pk).status, "Error")
        self.assertEqual(
            len(self.client.get(f"/api/runs/{pk}/events?after=0").json()["events"]), 3
        )
        new = self.client.post(f"/api/runs/{pk}/rerun", {"key": "two"}).json()["id"]
        self.client.post(f"/api/runs/{new}/cancel")
        execute(new)
        self.assertEqual(Run.objects.get(pk=new).status, "Cancelled")
        self.assertFalse(Attempt.objects.filter(run_id=new).exists())

    def test_evidence(self) -> None:
        from django.utils.timezone import now

        from .evidence import link, purge, save
        from .models import Artifact, Attempt

        self.client.post(self.url + "history/", {"demo": "yes"})
        attempt = Attempt.objects.get(status="Fail")
        self.assertIsNone(save(attempt, "trace.json", b"seeded-secret"))
        item = save(attempt, "trace.json", b"[]", sensitive=False)
        assert item
        url = link(item, self.owner.pk)
        self.assertEqual(self.client.get(url).content, b"[]")
        self.client.force_login(User.objects.create(username="stranger"))
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.owner)
        item.expires = now()
        item.save()
        self.assertEqual(self.client.get(url).status_code, 410)
        purge()
        self.assertFalse(Artifact.objects.filter(pk=item.pk).exists())

    def test_local(self) -> None:
        from unittest.mock import patch

        from django.utils.timezone import now

        from .evidence import purge
        from .jobs import execute
        from .models import Artifact, Run

        self.client.post(
            self.url + "history/",
            {"text": "Keep one notebook after reload", "expected": "One notebook"},
        )
        pk = self.client.post(
            f"/api/projects/{self.project.pk}/runs", {"key": "run"}
        ).json()["id"]
        with patch.dict("os.environ", QA_LOCAL_DEMO="1"):
            execute(pk)
        self.assertEqual(Run.objects.get(pk=pk).status, "Pass")
        self.assertEqual(
            Artifact.objects.exclude(object_key__endswith="candidate.png").count(), 4
        )
        from .models import Baseline

        url = f"/runs/{pk}/visual/"
        self.assertContains(self.client.get(url), "Needs review")
        item = Artifact.objects.get(object_key__endswith="candidate.png")
        self.client.post(url, {"digest": item.digest})
        self.assertContains(self.client.get(url), "Matches baseline")
        Baseline.objects.all().delete()
        self.assertContains(self.client.get(f"/runs/{pk}/designer/"), "Export script")
        self.assertTrue(
            self.client.get(f"/runs/{pk}/designer/?export=1").content.startswith(b"PK")
        )
        Artifact.objects.update(expires=now())
        purge()

    def test_report(self) -> None:
        from .models import Run
        from .reports import diagnose

        self.client.post(self.url + "history/", {"demo": "yes"})
        pk = Run.objects.get(status="Fail").pk
        url = f"/api/runs/{pk}/report"
        report = self.client.get(url).json()
        self.assertEqual(
            report["coverage"], {"planned": 100, "exercised": 100, "verified": 0}
        )
        self.assertEqual(len(report["diagnosis"]["citations"]), 2)
        from unittest.mock import Mock

        for provider in (
            Mock(side_effect=TimeoutError),
            Mock(return_value=dict(report["diagnosis"], citations=[999])),
        ):
            self.assertEqual(diagnose("Fail", [1], provider)["citations"], [1])
        self.client.force_login(User.objects.create(username="outsider"))
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_issue(self) -> None:
        from unittest.mock import patch

        from .models import Attempt, Finding, Run, StepResult

        self.client.post(self.url + "history/", {"demo": "yes"})
        original = Attempt.objects.get(status="Fail")
        second = Attempt.objects.create(
            run=original.run, case=original.case, status="Fail"
        )
        url = self.url + "issues/"
        self.client.post(url, {"attempt": original.pk})
        finding = Finding.objects.get()
        self.client.post(url, {"attempt": second.pk, "match": finding.pk})
        self.assertEqual(finding.failures.count(), 2)

        def change(state: str, rerun: int = 0) -> int:
            return self.client.post(
                url, {"finding": finding.pk, "state": state, "rerun": rerun}
            ).status_code

        self.assertEqual(change("Dismissed"), 409)
        self.assertEqual(change("In progress"), 302)
        self.assertEqual(change("Ready for retest"), 302)
        self.assertEqual(change("Verified", original.run.pk), 404)
        rerun = Run.objects.create(
            revision=original.run.revision,
            status="Pass",
            snapshot=dict(original.run.snapshot, parent=original.run.pk),
        )
        attempt = Attempt.objects.create(run=rerun, case=original.case, status="Pass")
        self.assertEqual(change("Verified", rerun.pk), 409)
        for step in StepResult.objects.filter(attempt=original):
            StepResult.objects.create(
                attempt=attempt,
                data=dict(step.data, actual=step.data["expected"], passed=True),
            )
        self.assertEqual(change("Verified", rerun.pk), 302)
        self.assertEqual(change("Open"), 302)
        with (
            patch.dict(
                "os.environ", {f"QA_GITHUB_INSTALLATION_{self.project.pk}": "1"}
            ),
            patch("app.github.lookup", return_value=(["org/project"], "a" * 40)),
        ):
            page = self.client.post(
                self.url + "repository/", {"repo": "org/project", "branch": "main"}
            )
            self.assertContains(page, "Selected")
        self.client.post(self.url + "repository/", {"disconnect": "1"})
        self.assertContains(self.client.get(f"/runs/{rerun.pk}/"), "Pass")

    def test_storage_failure(self) -> None:
        from unittest.mock import patch

        from .jobs import execute
        from .models import Run

        self.client.post(
            self.url + "history/",
            {"text": "Keep one notebook after reload", "expected": "One notebook"},
        )
        pk = self.client.post(
            f"/api/projects/{self.project.pk}/runs", {"key": "storage"}
        ).json()["id"]
        with (
            patch.dict("os.environ", QA_LOCAL_DEMO="1"),
            patch("app.evidence.client", side_effect=OSError("unavailable")),
            self.assertRaises(OSError),
        ):
            execute(pk)
        self.assertEqual(Run.objects.get(pk=pk).status, "Error")

    def test_multiple_criteria(self) -> None:
        from unittest.mock import patch

        from django.utils.timezone import now

        from .evidence import purge
        from .jobs import execute
        from .models import Artifact, Attempt, Run

        self.client.post(
            self.url + "history/",
            {
                "text": "[sum] Set quantity to 3\n[wrong] Set quantity to 2\n"
                "[vague] Cart works",
                "expected": "Total $15\nTotal $11\nOne notebook",
            },
        )
        pk = self.client.post(
            f"/api/projects/{self.project.pk}/runs", {"key": "mixed"}
        ).json()["id"]
        with patch.dict("os.environ", QA_LOCAL_DEMO="1"):
            execute(pk)
        run = Run.objects.get(pk=pk)
        self.assertEqual(run.status, "Fail")
        self.assertEqual(
            list(
                Attempt.objects.filter(run=run)
                .order_by("pk")
                .values_list("status", flat=True)
            ),
            ["Pass", "Fail", "Blocked"],
        )
        report = self.client.get(f"/api/runs/{pk}/report").json()
        self.assertAlmostEqual(report["coverage"]["verified"], 100 / 3)
        self.assertAlmostEqual(report["coverage"]["planned"], 200 / 3)
        self.assertContains(self.client.get(f"/runs/{pk}/designer/"), "Name the action")
        again = self.client.post(f"/api/runs/{pk}/rerun", {"key": "again"}).json()["id"]
        with (
            patch.dict("os.environ", QA_LOCAL_DEMO="1"),
            patch("app.local.interpret", side_effect=AssertionError("replanned")),
        ):
            execute(again)
        retry = Run.objects.get(pk=again)
        self.assertEqual(run.snapshot["cases"], retry.snapshot["cases"])
        self.assertEqual(retry.status, "Fail")
        Artifact.objects.update(expires=now())
        purge()

    def test_resume_after_collection(self) -> None:
        from unittest.mock import patch

        from .jobs import claim
        from .local import Workflow, perform
        from .models import Run

        self.client.post(self.url + "history/", {"text": "Cart works", "expected": ""})
        pk = self.client.post(
            f"/api/projects/{self.project.pk}/runs", {"key": "checkpoint"}
        ).json()["id"]
        self.assertIsNotNone(claim(pk))
        with (
            patch("app.local.inspect_fixture", return_value=({"screens": {}}, b"")),
            patch.object(
                Workflow, "diagnose", side_effect=RuntimeError("simulated interruption")
            ),
            self.assertRaises(RuntimeError),
        ):
            perform(pk)
        with patch.object(
            Workflow, "execute", side_effect=AssertionError("repeated actions")
        ):
            perform(pk)
        self.assertEqual(Run.objects.get(pk=pk).status, "Blocked")
        self.assertContains(self.client.get(f"/runs/{pk}/"), "Supply an expected value")
