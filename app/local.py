import json
import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, TypedDict

from django.db import transaction
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from playwright.sync_api import Error as BrowserError
from playwright.sync_api import sync_playwright
from pydantic import ValidationError

from agent.criteria import split
from agent.discover import discover
from agent.planner import (
    WRITES,
    Blocked,
    Legacy,
    Plan,
    SignIn,
    compile_case,
    interpret,
    propose,
    validate,
)
from contracts.verdict import Status, worst
from runner.fixture import guard, store
from runner.reference import check
from runner.visual import capture
from runner.workflow import run_case

from .evidence import save
from .jobs import heartbeat, update
from .models import (
    Attempt,
    CaseRevision,
    Criterion,
    RequirementRevision,
    Run,
    RunEvent,
    StepResult,
)
from .reports import report_data


def prepare(rev: RequirementRevision) -> list[int]:
    return [
        CaseRevision.objects.create(
            criterion=c,
            assertion_id=c.key,
            plan={},
            script_hash="",
            compiler_version="pending",
        ).pk
        for c in Criterion.objects.filter(revision=rev).order_by("pk")
    ]


class State(TypedDict):
    run: int
    stage: str


class Cancelled(Exception):
    pass


def active(pk: int) -> None:
    if not Run.objects.filter(pk=pk, status="Running").exists():
        raise Cancelled
    heartbeat(pk)


def event(pk: int, step: str, **extra: Any) -> None:
    RunEvent.objects.create(run_id=pk, data={"step": step, **extra})


def load_plan(case: CaseRevision) -> Plan | Legacy:
    schema = Legacy if case.compiler_version == "demo-v1" else Plan
    plan = schema.model_validate_json(json.dumps(case.plan))
    if compile_case(plan)[1] != case.script_hash:
        raise Blocked("Script version changed. Save a new revision.")
    return plan


def inspect_fixture(folder: Path) -> tuple[dict[str, Any], bytes]:
    with store() as origin, sync_playwright() as pw:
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
        browser.close()
    return data, candidate


def exercise(plan: Plan | Legacy, folder: Path) -> dict[str, Any]:
    folder.mkdir()
    sensitive = isinstance(plan, Plan) and any(
        isinstance(s, SignIn) for s in plan.steps
    )
    if Path(".browsers/ffmpeg-1013/ffmpeg-linux").exists():
        os.environ.setdefault(
            "PLAYWRIGHT_BROWSERS_PATH", str(Path(".browsers").resolve())
        )
    with store() as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        context = browser.new_context(
            service_workers="block", record_video_dir=None if sensitive else folder
        )
        page = context.new_page()
        skipped = guard(page, origin, True)
        video = page.video
        if isinstance(plan, Legacy):
            result = check(page, origin, folder)
        else:
            result = run_case(
                page,
                origin,
                folder,
                plan.model_dump(mode="json"),
                fixture_code="demo-a" if sensitive else None,
            )
        context.close()
        if video:
            video.save_as(folder / "case.webm")
        browser.close()
    if skipped:
        raise Blocked("Unexpected network request")
    return result


class Workflow:
    def __init__(self, run: Run, folder: Path):
        self.run = run
        self.folder = folder
        self.attempts = list(Attempt.objects.filter(run=run).order_by("pk"))
        self.plans: dict[int, Plan | Legacy] = {}
        self.results: dict[int, dict[str, Any]] = {}
        self.reasons: dict[int, str] = {}
        self.actions: dict[str, str] = {}

    def discover(self) -> None:
        self.data, self.candidate = inspect_fixture(self.folder)
        event(self.run.pk, "Observed controls", map=self.data)

    def extract(self) -> None:
        values = "\n".join(a.case.criterion.expected for a in self.attempts)
        self.actions = {
            line.key: line.action for line in split(self.run.revision.text, values)
        }

    def plan(self) -> None:
        for a in self.attempts:
            criterion = a.case.criterion
            try:
                if a.case.compiler_version != "pending":
                    self.plans[a.pk] = load_plan(a.case)
                elif "parent" in self.run.snapshot:
                    raise Blocked("No validated revision to replay.")
                else:
                    grounded = interpret(
                        self.actions[criterion.key],
                        criterion.expected,
                        criterion.key,
                        self.data["screens"],
                    )
                    self.plans[a.pk] = propose(grounded)
            except Blocked as exc:
                self.reasons[a.pk] = str(exc)
            except ValidationError:
                self.reasons[a.pk] = "Invalid action, target, or case budget."

    def validate(self) -> None:
        for pk, plan in list(self.plans.items()):
            if isinstance(plan, Plan):
                try:
                    validate(plan, self.data["screens"], writes=WRITES)
                except Blocked as exc:
                    self.reasons[pk] = str(exc)
                    del self.plans[pk]

    @transaction.atomic
    def compile(self) -> None:
        for a in self.attempts:
            if a.pk in self.reasons:
                event(self.run.pk, self.reasons[a.pk], criterion=a.case.criterion.key)
                a.status = "Blocked"
                a.save(update_fields=["status"])
                continue
            plan = self.plans[a.pk]
            if a.case.compiler_version == "pending":
                a.case.plan = plan.model_dump(mode="json")
                a.case.compiler_version = "workflow-v2"
                a.case.script_hash = compile_case(plan)[1]
                a.case.save()

    def execute(self) -> None:
        for a in self.attempts:
            active(self.run.pk)
            if a.pk not in self.plans or a.status not in ("Running", "Queued"):
                continue
            event(self.run.pk, "Executing " + a.case.criterion.key, attempt=a.pk)
            try:
                self.results[a.pk] = exercise(self.plans[a.pk], self.folder / str(a.pk))
            except (
                BrowserError,
                TimeoutError,
                RuntimeError,
                AssertionError,
                Blocked,
            ) as exc:
                status = "Blocked" if isinstance(exc, Blocked) else "Error"
                self.results[a.pk] = {"steps": [], "status": status}
                event(
                    self.run.pk, f"{status} during {a.case.criterion.key}", attempt=a.pk
                )

    def collect(self) -> None:
        for i, a in enumerate(self.attempts):
            if a.pk not in self.results:
                continue
            active(self.run.pk)
            result = self.results[a.pk]
            steps = result["steps"]
            if i == 0:
                save(a, "candidate.png", self.candidate, sensitive=False)
            save(a, "trace.json", json.dumps(steps).encode(), sensitive=False)
            for name in ("add.png", "reload.png", "case.webm"):
                path = self.folder / str(a.pk) / name
                if path.exists():
                    save(a, name, path.read_bytes(), sensitive=False)
            with transaction.atomic():
                if (
                    not Run.objects.select_for_update()
                    .filter(pk=self.run.pk, status="Running")
                    .exists()
                ):
                    raise Cancelled
                StepResult.objects.bulk_create(
                    [StepResult(attempt=a, data=s) for s in steps]
                )
                a.status = result["status"]
                a.save(update_fields=["status"])

    def diagnose(self) -> None:
        self.run.status = worst([Status(a.status) for a in self.attempts])
        diagnosis = report_data(self.run)["diagnosis"]
        event(self.run.pk, "Diagnosis", diagnosis=diagnosis)

    @transaction.atomic
    def report(self) -> None:
        run = Run.objects.select_for_update().get(pk=self.run.pk)
        if run.status == "Running":
            update(run, self.run.status, f"{len(self.attempts)} criteria evaluated")


def perform(pk: int) -> None:
    with TemporaryDirectory() as temp:
        flow = Workflow(Run.objects.get(pk=pk), Path(temp))
        stages = [
            "discover",
            "extract",
            "plan",
            "validate",
            "compile",
            "execute",
            "collect",
            "diagnose",
            "report",
        ]
        if "parent" in flow.run.snapshot:
            stages.remove("extract")
        graph = StateGraph(State)

        def node(state: State) -> State:
            active(pk)
            stage = state["stage"]
            event(pk, stage, checkpoint={"run": pk, "stage": stage})
            getattr(flow, stage)()
            index = stages.index(stage) + 1
            return State(run=pk, stage=stages[index] if index < len(stages) else "done")

        last = START
        for name in stages:
            graph.add_node(name, node)
            graph.add_edge(last, name)
            last = name
        graph.add_edge(last, END)
        config: RunnableConfig = {
            "configurable": {"thread_id": f"{pk}:{flow.run.snapshot['fixture']}"}
        }
        with SqliteSaver.from_conn_string("workflow.sqlite3") as saver:
            compiled = graph.compile(checkpointer=saver)
            try:
                checkpoint = compiled.get_state(config)
                if checkpoint.next:
                    if checkpoint.next not in (("diagnose",), ("report",)):
                        raise RuntimeError(
                            "Interrupted before collection. Use a fresh fixture."
                        )
                    if checkpoint.next == ("report",):
                        flow.run.status = worst(
                            [Status(a.status) for a in flow.attempts]
                        )
                    compiled.invoke(None, config)
                else:
                    compiled.invoke(State(run=pk, stage=stages[0]), config)
            except Cancelled:
                return
