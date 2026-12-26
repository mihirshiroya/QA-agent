import os
import sys
from uuid import UUID

import django
from django.core.management import call_command

action, fixture, *args = sys.argv[1:]
os.environ["STORE_DB"] = f"store-{UUID(fixture)}.sqlite3"
os.environ["DJANGO_SETTINGS_MODULE"] = "demo_store.settings"
django.setup()
if action == "reset":
    call_command("migrate", interactive=False, verbosity=0)
    call_command("flush", interactive=False, verbosity=0)
elif action == "serve":
    call_command("runserver", *args, use_reloader=False)
else:
    raise SystemExit("Use reset or serve followed by a fixture UUID")
