import os
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from urllib.parse import urlsplit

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


def guard(page: Page, origin: str, write: bool = False) -> list[str]:
    skipped: list[str] = []

    def route(r: Route) -> None:
        url = urlsplit(r.request.url)
        if (
            (url.scheme, url.netloc) != ("http", urlsplit(origin).netloc)
            or url.path not in ("/", "/cart/")
            or url.query not in ("", "category=paper")
            or r.request.method not in ({"GET", "POST"} if write else {"GET"})
        ):
            skipped.append("outside demo policy")
            r.abort()
        else:
            r.continue_()

    page.context.route("**/*", route)
    return skipped
