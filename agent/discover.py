"""Bounded breadth-first exploration of trusted disposable loopback fixtures."""

import json
from collections import deque
from collections.abc import Callable
from hashlib import sha256
from pathlib import Path
from typing import Any
from urllib.parse import urldefrag, urljoin

from playwright.sync_api import Page
from playwright.sync_api import TimeoutError as BrowserTimeout

from runner.fixture import ROUTES, guard

type Control = dict[str, Any]
type Vision = Callable[[bytes, tuple[str, ...]], str | None]


def review_only(image: bytes, ids: tuple[str, ...]) -> str | None:
    """Offline adapter abstains rather than guessing a control."""
    return None


SELECTOR = (
    "a,button,input:not([type=hidden]),select,textarea,"
    "[role],dialog,summary,canvas,[data-testid]"
)
EXTRACT = """els=>els.filter(e=>e.getClientRects().length &&
 getComputedStyle(e).visibility==='visible' &&
 (!document.querySelector('dialog:modal') || e.closest('dialog:modal'))).map(e=>{
 const tag=e.tagName, attr=k=>e.getAttribute(k)||'';
 const label=attr('aria-labelledby').split(' ').map(id=>
 document.getElementById(id)?.textContent||'').join(' ').trim();
 const name=attr('aria-label')||label||e.labels?.[0]?.innerText||
 (['BUTTON','A','SUMMARY'].includes(tag)?e.innerText:'');
 return {role:attr('role')||({A:'link',BUTTON:'button',SELECT:'combobox',
 INPUT:({checkbox:'checkbox',radio:'radio'}[e.type]||'textbox'),
 TEXTAREA:'textbox',DIALOG:'dialog',SUMMARY:'button'}[tag])||tag.toLowerCase(),
 name:name.trim().slice(0,80),id:e.dataset.testid||'',type:attr('type'),
 href:tag==='A'?attr('href'):'',required:!!e.required,disabled:!!e.disabled,
 state:[attr('aria-expanded'),attr('aria-selected'),attr('aria-pressed'),
 !!e.open,!!e.checked,!!e.parentElement?.open],
 min:attr('min'),max:attr('max'),maxlength:attr('maxlength'),pattern:attr('pattern')};
})"""


def controls(page: Page) -> list[Control]:
    return list(page.locator(SELECTOR).evaluate_all(EXTRACT))


def discover(
    page: Page,
    origin: str,
    folder: Path,
    limit: int = 20,
    *,
    routes: frozenset[str] = ROUTES,
    interactive: frozenset[str] = frozenset(),
    populate: bool = False,
    vision: Vision = review_only,
) -> dict[str, Any]:
    """Replay approved interactions from fresh fixture sessions."""
    skipped = guard(page, origin, populate, routes=routes, add_only=True)
    pending: deque[tuple[str, tuple[str, ...], str, str]] = deque([("/", (), "", "")])
    screens: dict[str, list[Control]] = {}
    seen: dict[tuple[str, str], str] = {}
    edges: list[list[str]] = []
    reviews = []
    captures = {}
    folder.mkdir(parents=True, exist_ok=True)
    direct: dict[str, str] = {}
    attempts = 0
    budget = min(limit, 20)
    while pending and len(screens) < budget and attempts < 60:
        start, path, source, label = pending.popleft()
        if not path and start in direct:
            if [source, label, direct[start]] not in edges:
                edges.append([source, label, direct[start]])
            continue
        attempts += 1
        page.context.clear_cookies()
        page.goto(origin + start, timeout=5000)
        try:
            for target in path:
                page.get_by_test_id(target).click(timeout=1500)
        except BrowserTimeout:
            skipped.append("unavailable interaction")
            continue
        route = urldefrag(page.url).url.removeprefix(origin)
        if route not in routes:
            skipped.append("unapproved destination")
            continue
        items = controls(page)
        # Never retain raw href parameters in stored screens.
        for c in items:
            dest = urldefrag(urljoin(page.url, c["href"])).url
            c["href"] = (
                dest.removeprefix(origin)
                if c["href"] and dest in {origin + p for p in routes}
                else ""
            )
        signature = sha256(json.dumps(items, sort_keys=True).encode()).hexdigest()
        identity = (route, signature)
        key = seen.get(
            identity, route if route not in screens else route + "#" + signature[:12]
        )
        if not path:
            direct[start] = key
        if source and [source, label, key] not in edges:
            edges.append([source, label, key])
        if identity in seen:
            continue
        seen[identity] = key
        screens[key] = items
        ids = [c["id"] for c in items if c["id"]]
        image = page.screenshot(
            path=folder / f"{len(screens)}.png",
            mask=[
                page.locator("input,textarea,select,[contenteditable],[data-sensitive]")
            ],
            animations="disabled",
        )
        captures[key] = sha256(image).hexdigest()
        if any(
            c["role"] == "canvas"
            or (c["role"] in {"button", "link", "textbox"} and not c["name"])
            or (c["id"] and ids.count(c["id"]) > 1)
            for c in items
        ):
            choices = tuple(i for i in ids if ids.count(i) == 1)
            suggestion = vision(image, choices)
            reviews.append(
                {
                    "screen": key,
                    "suggestion": suggestion if suggestion in choices else None,
                }
            )
        if page.locator("form").count() and not populate:
            skipped.append("write disabled")
        for c in items:
            target = c["id"]
            if c["disabled"]:
                continue
            if c["role"] == "link":
                if not c["href"]:
                    skipped.append("unapproved link")
                else:
                    pending.append((c["href"], (), key, c["name"]))
            elif (
                target
                and ids.count(target) == 1
                and (target in interactive or (populate and target == "add"))
            ):
                if len(path) < 5 and target not in path:
                    pending.append((start, (*path, target), key, target))
            elif c["role"] in {"button", "tab", "checkbox"}:
                skipped.append("interaction not approved")
    if pending:
        skipped.append("screen budget" if len(screens) >= budget else "action budget")
    return {
        "screens": screens,
        "edges": edges,
        "skipped": skipped,
        "reviews": reviews,
        "captures": captures,
    }
