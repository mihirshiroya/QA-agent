"""Local Playwright interpreter. The export only adds a JSON literal."""

import json
import os
import shutil
from pathlib import Path
from time import monotonic
from typing import Any

from playwright.sync_api import Page, expect, sync_playwright

PLAN_JSON = None


def run_case(
    page: Page,
    origin: str,
    folder: Path,
    plan: dict[str, Any],
    fixture_code: str | None = None,
) -> dict[str, Any]:
    steps = []
    started = monotonic()
    page.set_default_timeout(4000)
    response = page.goto(origin + "/")
    if not response or not response.ok:
        raise RuntimeError("Missing fixture")
    phase = "initial"
    hidden_targets = {s["target"] for s in plan["steps"] if s["op"] == "hidden"}
    observed: set[str] = set()
    errors = []
    page.on(
        "response",
        lambda r: (
            errors.append(r.status)
            if r.request.is_navigation_request() and r.status >= 400
            else None
        ),
    )
    sensitive = any(s["op"] == "sign_in" for s in plan["steps"])
    for index, step in enumerate(plan["steps"]):
        if monotonic() - started > 60:
            raise TimeoutError
        if errors:
            raise RuntimeError("Fixture navigation failed")
        observed.update(
            t for t in hidden_targets if page.get_by_test_id(t).is_visible()
        )
        op = step["op"]
        if op == "reload":
            phase = "reload"
            response = page.reload()
            if not response or not response.ok:
                raise RuntimeError("Fixture unavailable")
            continue
        target = step["target"]
        locator = page.get_by_test_id(target)
        if op in {"click", "fill", "sign_in"}:
            phase = target
            if op == "fill":
                locator.fill(step["value"])
            else:
                if op == "sign_in":
                    page.get_by_test_id("user").fill("alice")
                    page.get_by_test_id("code").fill(
                        fixture_code or os.environ["QA_FIXTURE_CODE"]
                    )
                locator.click()
            continue
        expected = step["expected"]
        try:
            if op == "hidden":
                if target not in observed:
                    raise RuntimeError("Missing precondition for absence assertion")
                expect(locator).to_be_hidden(timeout=1200)
            elif op == "visible":
                expect(locator).to_be_visible(timeout=1200)
            elif op == "text":
                expect(locator).to_have_text(expected, timeout=1200)
            elif op == "value":
                expect(locator).to_have_value(expected, timeout=1200)
            else:
                raise ValueError("Unsupported operation")
            passed = True
        except AssertionError:
            passed = False
        if op in {"hidden", "visible"}:
            actual = "visible" if locator.is_visible() else "hidden"
        elif not locator.is_visible():
            actual = None
        else:
            actual = locator.input_value() if op == "value" else locator.inner_text()
        steps.append(
            dict(
                index=index,
                phase=phase,
                target=target,
                expected=expected,
                actual=actual,
                passed=passed and actual == expected,
                elapsed_ms=int((monotonic() - started) * 1000),
            )
        )
        if not sensitive:
            name = "reload" if phase == "reload" else "add"
            page.screenshot(
                path=folder / f"{name}.png", mask=[page.locator("input,textarea")]
            )
    if errors:
        raise RuntimeError("Fixture navigation failed")
    return {
        "steps": steps,
        "status": "Pass" if steps and all(s["passed"] for s in steps) else "Fail",
    }


if __name__ == "__main__" and PLAN_JSON is not None:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        result = run_case(
            browser.new_page(service_workers="block"),
            "http://127.0.0.1:18761",
            Path.cwd(),
            json.loads(PLAN_JSON),
        )
        browser.close()
        print(json.dumps(result))
        raise SystemExit(0 if result["status"] == "Pass" else 1)
