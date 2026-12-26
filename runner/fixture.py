import os
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Page, Route


@contextmanager
def store(variant: str = "") -> Iterator[str]:
    with subprocess.Popen(
        [sys.executable, "-m", "demo_store.lab"],
        stdout=subprocess.PIPE,
        text=True,
        env={"PATH": os.environ["PATH"], "STORE_VARIANTS": variant},
    ) as process:
        try:
            assert process.stdout
            port = int(process.stdout.readline())
            yield f"http://127.0.0.1:{port}"
        finally:
            process.terminate()


ROUTES = frozenset({"/", "/cart/", "/?category=paper"})


def guard(
    page: Page,
    origin: str,
    write: bool = False,
    *,
    routes: frozenset[str] = ROUTES,
    add_only: bool = False,
) -> list[str]:
    endpoint = urlsplit(origin)
    if (
        endpoint.hostname != "127.0.0.1"
        or origin != f"http://127.0.0.1:{endpoint.port}"
    ):
        raise ValueError("Only disposable local fixtures are enabled")
    allowed = {origin + p for p in routes}
    skipped: list[str] = []

    def route(r: Route) -> None:
        req = r.request
        permitted = req.method == "GET"
        if write and req.method == "POST" and req.url in allowed:
            permitted = not add_only or parse_qs(req.post_data or "").get("action") == [
                "add"
            ]
        if req.url not in allowed or not permitted:
            skipped.append("outside demo policy")
            r.abort()
        else:
            r.continue_()

    page.context.route("**/*", route)
    return skipped
