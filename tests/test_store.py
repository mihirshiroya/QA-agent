import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import django
import pytest
from django.core.management import call_command
from django.test import Client, override_settings

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "demo_store.settings")
os.environ["STORE_DB"] = ":memory:"
django.setup()


def test_reset(tmp_path: Path) -> None:
    fixture = str(uuid4())
    cmd = [sys.executable, "-m", "demo_store", "reset", fixture]
    import sqlite3

    for _ in range(2):
        subprocess.run(
            cmd,
            cwd=tmp_path,
            env={**os.environ, "PYTHONPATH": str(Path.cwd())},
            check=True,
        )
        with sqlite3.connect(tmp_path / f"store-{fixture}.sqlite3") as db:
            assert db.execute("select count(*) from django_session").fetchone() == (0,)
            db.execute("insert into django_session values ('sample','x','2030-01-01')")


@pytest.mark.parametrize(
    "variant",
    ["", "filters", "lost", "total", "removal", "validation", "clip", "price"],
)
def test_store(variant: str) -> None:
    call_command("migrate", verbosity=0)
    with override_settings(VARIANTS={variant}):
        c = Client()

        def submit(action: str, **extra: str) -> bytes:
            return c.post("/", {"action": action, **extra}, follow=True).content

        assert b"alice" in submit("login", user="alice", code="demo-a")
        html = c.get("/?category=paper").content
        assert (b"Sold out" in html) == (variant == "filters")
        assert (b"width:36px" in html) == (variant == "clip")
        assert (b"top:24px" in html) == (variant == "price")
        assert b'value="1"' in submit("add")
        assert (b"Cart empty" in c.get("/cart/").content) == (variant == "lost")
        assert b"Enter 1 to 99" in submit("update", qty="-1")
        updated = submit("update", qty="2")
        assert b'value="2"' in updated
        assert (b"Total $12" if variant == "total" else b"Total $10") in updated
        assert (b"Cart empty" not in submit("remove")) == (variant == "removal")
        submit("add")
        assert (b"Address required" not in submit("checkout")) == (
            variant == "validation"
        )
        submit("add")
        assert b"Order confirmed" in submit("checkout", address="1 Lane")
