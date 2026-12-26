"""Deterministic local browser benchmark. Seed labels never enter the planner."""

import json
import shutil
import statistics
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Any

from playwright.sync_api import Error, Page, sync_playwright

from agent.planner import design

from .fixture import guard, store
from .reference import check
from .visual import THRESHOLD, capture, compare


def suite(page: Page, origin: str) -> dict[str, bool]:
    page.set_default_timeout(4500)
    result = {}
    page.goto(origin)
    page.get_by_label("User").fill("alice")
    page.get_by_label("Code").fill("demo-a")
    page.get_by_role("button", name="Sign in").click()
    result["login"] = "alice" in page.locator("nav").inner_text()
    page.get_by_text("Paper only").click()
    result["filters"] = not page.get_by_text("Sold out").count()
    page.get_by_test_id("add").click()
    qty = page.get_by_label("Quantity")
    result["add"] = (
        qty.input_value() == "1"
        and page.get_by_test_id("product").inner_text() == "Notebook"
    )
    page.reload()
    result["lost"] = (
        qty.count() == 1
        and qty.input_value() == "1"
        and page.get_by_test_id("product").inner_text() == "Notebook"
    )
    if not qty.count():
        page.goto(origin)
        page.get_by_test_id("add").click()
    qty.fill("-1")
    page.get_by_text("Update").click()
    result["invalid"] = page.get_by_role("status").inner_text() == "Enter 1 to 99"
    qty.fill("2")
    page.get_by_text("Update").click()
    result["quantity"] = qty.input_value() == "2"
    result["total"] = page.get_by_test_id("total").inner_text() == "Total $10"
    page.get_by_text("Remove").click()
    result["removal"] = page.get_by_text("Cart empty").is_visible()
    page.goto(origin)
    page.get_by_test_id("add").click()
    page.get_by_text("Place order").click()
    result["validation"] = page.get_by_role("status").inner_text() == "Address required"
    page.goto(origin)
    page.get_by_test_id("add").click()
    page.get_by_label("Shipping address").fill("1 Lane")
    page.get_by_text("Place order").click()
    result["confirmation"] = (
        page.get_by_role("status").inner_text() == "Order confirmed"
    )
    return result


def benchmark() -> dict[str, Any]:
    trials: list[dict[str, Any]] = []
    times = []
    visuals = {}
    baseline = b""
    with sync_playwright() as pw, TemporaryDirectory() as folder:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        for index, variant in enumerate(
            [""] * 10
            + ["lost", "filters", "total", "removal", "validation", "clip", "price"]
        ):
            with store(variant) as origin:
                page = browser.new_page(
                    viewport={"width": 1024, "height": 768},
                    locale="en-US",
                    timezone_id="UTC",
                    service_workers="block",
                )
                denied = guard(page, origin, True)
                if variant in ("", "clip", "price"):
                    page.goto(origin)
                    if not baseline:
                        baseline = capture(page)
                    page.reload()
                    visuals[variant or str(index)] = compare(baseline, capture(page))[0]
                if variant not in ("clip", "price"):
                    start = monotonic()
                    try:
                        outcomes = suite(page, origin)
                    except Error:
                        outcomes = {"infrastructure": False}
                    trials.append(
                        dict(
                            variant=variant or "clean",
                            checks=outcomes,
                            seconds=round(monotonic() - start, 3),
                            denied=denied,
                        )
                    )
                page.close()
                if not variant:
                    page = browser.new_page(service_workers="block")
                    guard(page, origin, True)
                    start = monotonic()
                    plan = design(
                        "Keep one notebook after reload", "one notebook", str(index)
                    )
                    if (
                        plan is None
                        or check(page, origin, Path(folder))["status"] != "Pass"
                    ):
                        raise RuntimeError("warm reference case failed")
                    times.append(round(monotonic() - start, 3))
                    page.close()
        browser.close()
    misses = [
        t["variant"] for t in trials[10:] if t["checks"].get(t["variant"]) is not False
    ]
    alerts = [
        (i, k)
        for i, t in enumerate(trials)
        for k, v in t["checks"].items()
        if not v and k != t["variant"]
    ]
    return dict(
        provider="fixture-v1",
        cost_usd=0,
        chromium=browser.version,
        trials=trials,
        misses=misses,
        false_alerts=alerts,
        visuals=visuals,
        threshold=THRESHOLD,
        warm_seconds=times,
        p50=statistics.median(times),
        p95=max(times),
    )


if __name__ == "__main__":
    data = benchmark()
    print(json.dumps(data, indent=2))
    raise SystemExit(
        int(
            bool(
                data["misses"]
                or data["false_alerts"]
                or any(
                    (v >= THRESHOLD) != (k in {"clip", "price"})
                    for k, v in data["visuals"].items()
                )
            )
        )
    )
