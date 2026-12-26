import shutil
from pathlib import Path
from unittest.mock import Mock

import pytest
from playwright.sync_api import sync_playwright

from agent.criteria import split
from agent.discover import discover
from agent.planner import WRITES, Blocked, compile_case, interpret, propose, validate
from runner.fixture import guard, store
from runner.workflow import run_case

CASES = [
    (
        "Click Add notebook then enter 2 into Quantity then press Update",
        "Quantity should equal 2; total should show Total $10",
    ),
    ("Sign in as Alice", "Alice"),
    ("Filter paper only", "Pen hidden"),
    ("Add a notebook", "One notebook"),
    ("Change quantity to 2", "2"),
    ("Keep one notebook after reload", "One notebook"),
    ("Remove the notebook", "Cart empty"),
    ("Set quantity to 3", "Total $15"),
    ("Enter quantity -1", "Enter 1 to 99"),
    ("Checkout without shipping", "Address required"),
    ("Place order shipping to 1 Lane", "Order confirmed"),
    ("Open product details", "Notebook · ruled paper"),
    (
        "click add -> fill quantity=99 -> click update",
        "value quantity=99; text total=Total $495",
    ),
    ("click details -> click close", "hidden description"),
]


def test_guards() -> None:
    with pytest.raises(ValueError):
        split("[a] item\n[a] next", "one\ntwo")
    with pytest.raises(Blocked):
        interpret("cart works", "", "test")
    approved = interpret("Remove the notebook", "Cart empty", "remove")
    model = Mock(side_effect=[{}, approved.model_dump(mode="json")])
    assert propose(approved, model) == approved and model.call_count == 2
    with pytest.raises(Blocked):
        validate(approved, {})
    with pytest.raises(Blocked):
        validate(
            approved,
            {"/": [dict(id=i, disabled=False) for i in ("add", "remove", "empty")]},
        )
    code, _ = compile_case(interpret("click details", "text description='quoted'", "q"))
    compile(code, "case.py", "exec")


def test_workflows(tmp_path: Path) -> None:
    with store() as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(service_workers="block")
        data = discover(
            page,
            origin,
            tmp_path,
            populate=True,
            interactive=frozenset({"details", "close"}),
        )
        page.close()
        for i, (text, expected) in enumerate(CASES):
            plan = interpret(text, expected, f"test{i}", data["screens"])
            validate(plan, data["screens"], writes=WRITES)
            page = browser.new_page(service_workers="block")
            denied = guard(page, origin, True)
            result = run_case(
                page,
                origin,
                tmp_path,
                plan.model_dump(mode="json"),
                fixture_code="demo-a",
            )
            assert not denied and result["status"] == "Pass", (text, result)
            page.close()
        browser.close()


def test_missing_first_expected_preserves_alignment() -> None:
    lines = split("click cart\nclick paper", "\nhidden pen")
    assert [line.expected for line in lines] == ["", "hidden pen"]
    with pytest.raises(Blocked):
        interpret("notebook works", "one notebook", "test")


def test_other_observed_workflow() -> None:
    screens = {
        "/": [
            {
                "id": "expand",
                "name": "Show options",
                "role": "button",
                "disabled": False,
            },
            {"id": "panel", "role": "region", "name": "Options", "disabled": False},
        ]
    }
    plan = interpret(
        "Click Show options", "Options should be visible", "options", screens
    )
    validate(plan, screens, reads=frozenset({"expand"}))
    with pytest.raises(Blocked):
        validate(plan, screens)
    with pytest.raises(Blocked):
        interpret("Click invented", "visible panel", "options", screens)
