"""Local seeded-store probe only. No credentials or external targets."""

import hashlib
import json
import os
import shutil
import sys
from pathlib import Path
from time import monotonic
from typing import Any

from playwright.sync_api import Error, expect, sync_playwright


def probe(out: Path, kill: bool = False) -> dict[str, Any]:
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    steps: list[dict[str, Any]] = []
    result = {
        "status": "Error",
        "script_hash": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "steps": steps,
    }
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            ctx = browser.new_context(record_video_dir=out)
            ctx.tracing.start(screenshots=True, snapshots=True)
            page = ctx.new_page()
            page.set_default_timeout(4000)
            video = page.video
            try:
                start = monotonic()
                response = page.goto("http://127.0.0.1:18761/")
                if not response or not response.ok:
                    return result
                result["build"] = page.locator("footer").inner_text()
                if kill:
                    browser.close()
                page.get_by_role("button", name="Add notebook").click()
                for phase in ["add", "reload"]:
                    if phase == "reload":
                        start = monotonic()
                        response = page.reload()
                        if not response or not response.ok:
                            return result
                    expect(
                        page.get_by_role("heading", name="Your cart")
                    ).to_be_visible()
                    page.screenshot(path=out / f"{phase}.png")
                    for target, expected in [
                        ("product", "Notebook"),
                        ("Quantity", "1"),
                    ]:
                        field = (
                            page.get_by_test_id(target)
                            if target == "product"
                            else page.get_by_label(target)
                        )
                        step: dict[str, Any] = {
                            "phase": phase,
                            "target": target,
                            "expected": expected,
                        }
                        steps.append(step)
                        try:
                            if target == "product":
                                expect(field).to_have_text(expected, timeout=1500)
                            else:
                                expect(field).to_have_value(expected, timeout=1500)
                            step["passed"] = True
                        except AssertionError:
                            step["passed"] = False
                        step["actual"] = (
                            (
                                field.inner_text()
                                if target == "product"
                                else field.input_value()
                            )
                            if field.count()
                            else None
                        )
                        step["elapsed_ms"] = round((monotonic() - start) * 1000)
            finally:
                ctx.tracing.stop(path=out / "trace.zip")
                ctx.close()
                if video:
                    video.save_as(out / "case.webm")
                    video.delete()
                browser.close()
            if len(steps) == 4:
                result["status"] = "Pass" if all(s["passed"] for s in steps) else "Fail"
    except (Error, OSError, AssertionError) as exc:
        result["error"] = type(exc).__name__
    return result


if __name__ == "__main__":
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(Path(".browsers").resolve()))
    folder = Path(".evidence") / sys.argv[1]
    result = probe(folder, "--kill" in sys.argv)
    (folder / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(result)
