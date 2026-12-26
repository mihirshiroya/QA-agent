"""Standalone reference case. Run only against the local seeded demo."""

import json
import shutil
from pathlib import Path
from time import monotonic
from typing import Any

from playwright.sync_api import Page, expect, sync_playwright


def check(page: Page, origin: str, folder: Path) -> dict[str, Any]:
    steps = []
    page.set_default_timeout(5000)
    page.goto(origin + "/")
    expect(page.get_by_test_id("add")).to_be_visible()
    for phase in ("add", "reload"):
        start = monotonic()
        if phase == "add":
            page.get_by_test_id("add").click()
        else:
            response = page.reload()
            if not response or not response.ok:
                raise RuntimeError("fixture unavailable")
        expect(page.get_by_role("heading", name="Your cart")).to_be_visible()
        page.screenshot(
            path=folder / f"{phase}.png", mask=[page.locator("[type=password]")]
        )
        for target, value, locator in (
            ("product", "Notebook", page.get_by_test_id("product")),
            ("Quantity", "1", page.get_by_label("Quantity")),
        ):
            actual = (
                (locator.inner_text() if target == "product" else locator.input_value())
                if locator.count()
                else None
            )
            steps.append(
                dict(
                    phase=phase,
                    target=target,
                    expected=value,
                    actual=actual,
                    passed=value == actual,
                    elapsed_ms=int(1000 * (monotonic() - start)),
                )
            )
    return {
        "steps": steps,
        "status": "Pass"
        if len(steps) == 4 and all(s["passed"] for s in steps)
        else "Fail",
    }


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        result = check(browser.new_page(), "http://127.0.0.1:18761", Path.cwd())
        browser.close()
        print(json.dumps(result))
        raise SystemExit(0 if result["status"] == "Pass" else 1)
