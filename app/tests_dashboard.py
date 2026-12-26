import secrets
import shutil

from django.contrib.auth.models import User
from django.test import LiveServerTestCase
from playwright.sync_api import expect, sync_playwright

from .models import Criterion, Membership, Project, RequirementRevision, Run


class Dashboard(LiveServerTestCase):
    def test_queue_and_cancel(self) -> None:
        code = secrets.token_hex(24)
        user = User.objects.create_user("demo", password=code)
        project = Project.objects.create(
            origin="http://127.0.0.1:18761", fixture_ref="local", secret_ref="unused"
        )
        Membership.objects.create(project=project, user=user, role="owner")
        rev = RequirementRevision.objects.create(
            project=project, text="Keep one notebook after reload"
        )
        Criterion.objects.create(revision=rev, key="cart", expected="One notebook")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            page = browser.new_page()
            page.set_default_timeout(10000)
            page.goto(f"{self.live_server_url}/projects/{project.pk}/history/")
            page.get_by_label("Username").fill("demo")
            page.get_by_label("Password").fill(code)
            page.get_by_role("button", name="Sign in").click()
            page.get_by_role("button", name="Run latest revision").click()
            page.get_by_role("button", name="Cancel").click()
            expect(page.locator("section")).to_contain_text("Cancelled")
            page.get_by_label("Filter by build").fill("absent")
            page.get_by_role("button", name="Apply").click()
            expect(page.locator("section")).to_contain_text("0 recent")
            browser.close()
        self.assertEqual(Run.objects.get().status, "Cancelled")
