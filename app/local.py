import json
import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

from agent.discover import discover
from agent.planner import Plan, compile_case, design
from runner.fixture import guard, store
from runner.reference import check
from runner.visual import capture

from .evidence import save
from .jobs import finish, heartbeat
from .models import Attempt, CaseRevision, Criterion, RequirementRevision, Run, RunEvent


def prepare(rev: RequirementRevision, thread: str) -> CaseRevision | None:
    criterion = Criterion.objects.get(revision=rev)
    plan = design(rev.text, criterion.expected, thread)
    if plan is None:
        return None
    return CaseRevision.objects.create(
        criterion=criterion,
        assertion_id="cart-persistence",
        plan=plan.model_dump(mode="json"),
        script_hash=compile_case(plan)[1],
        compiler_version="demo-v1",
    )


def perform(pk: int) -> None:
    attempt = Attempt.objects.get(run_id=pk)
    plan = Plan.model_validate_json(json.dumps(attempt.case.plan))
    if compile_case(plan)[1] != attempt.case.script_hash:
        finish(pk, "Blocked", "Script changed. Create a new revision.", [])
        return
    if Path(".browsers/ffmpeg-1013/ffmpeg-linux").exists():
        os.environ.setdefault(
            "PLAYWRIGHT_BROWSERS_PATH", str(Path(".browsers").resolve())
        )
    with TemporaryDirectory() as temp, store() as origin:
        folder = Path(temp)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            scan = browser.new_page(
                service_workers="block",
                viewport={"width": 1024, "height": 768},
                locale="en-US",
                timezone_id="UTC",
            )
            data = discover(
                scan,
                origin,
                folder,
                interactive=frozenset({"details", "close"}),
                populate=True,
            )
            scan.goto(origin)
            candidate = capture(scan)
            scan.close()
        if not any(c["id"] == "add" for c in data["screens"]["/"]):
            finish(pk, "Blocked", "Add control not observed", [])
            return
        if not Run.objects.filter(pk=pk, status="Running").exists():
            return
        heartbeat(pk)
        RunEvent.objects.create(
            run_id=pk, data={"step": "Check cart persistence", "map": data}
        )
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            context = browser.new_context(
                service_workers="block", record_video_dir=folder
            )
            page = context.new_page()
            skipped = guard(page, origin, True)
            video = page.video
            result = check(page, origin, folder)
            context.close()
            if video:
                video.save_as(folder / "case.webm")
            browser.close()
        if skipped:
            finish(pk, "Blocked", "Unexpected request", [])
            return
        steps = result["steps"]
        save(attempt, "candidate.png", candidate, sensitive=False)
        save(attempt, "trace.json", json.dumps(steps).encode(), sensitive=False)
        for name in ("add.png", "reload.png", "case.webm"):
            save(attempt, name, (folder / name).read_bytes(), sensitive=False)
        finish(pk, result["status"], "Four assertions recorded", steps)
