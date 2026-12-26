from collections import deque
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

from playwright.sync_api import Page

from runner.fixture import guard


def discover(page: Page, origin: str, folder: Path, limit: int = 20) -> dict[str, Any]:
    skipped = guard(page, origin)
    pending = deque(["/"])
    screens: dict[str, Any] = {}
    edges = []
    folder.mkdir(parents=True, exist_ok=True)
    while pending and len(screens) < min(limit, 20):
        route = pending.popleft()
        if route in screens:
            continue
        page.goto(origin + route, timeout=5000)
        controls = page.locator(
            "a,button,input:not([type=hidden]),select,[role],dialog"
        ).evaluate_all("""els => els.filter(e=>e.getClientRects().length).map(e=>({
          role:e.getAttribute('role')||({A:'link',BUTTON:'button',INPUT:'textbox'}[e.tagName])||e.tagName,
          name:(e.getAttribute('aria-label')||e.labels?.[0]?.innerText||e.innerText).trim().slice(0,80),
          id:e.dataset.testid||'', required:!!e.required, type:e.type||''
        }))""")
        screens[route] = controls
        page.screenshot(
            path=folder / f"{len(screens)}.png", mask=[page.locator("input,textarea")]
        )
        for el in page.get_by_role("link").all():
            url = urljoin(page.url, el.get_attribute("href") or "")
            if url not in {origin + p for p in ("/", "/?category=paper", "/cart/")}:
                skipped.append("unapproved link")
                continue
            dest = url[len(origin) :]
            edges.append([route, el.inner_text()[:80], dest])
            if dest not in screens:
                pending.append(dest)
        if page.locator("form").count():
            skipped.append("write disabled")
    if pending:
        skipped.append("screen budget")
    return {"screens": screens, "edges": edges, "skipped": skipped}
