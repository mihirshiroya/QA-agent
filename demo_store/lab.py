"""Serve a disposable, loopback-only fixture for a single browser session."""

import os
from wsgiref.simple_server import WSGIRequestHandler, make_server

import django
from django.core.management import call_command
from django.core.wsgi import get_wsgi_application


class Quiet(WSGIRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass


if __name__ == "__main__":
    os.environ.update(DJANGO_SETTINGS_MODULE="demo_store.settings", STORE_DB=":memory:")
    django.setup()
    call_command("migrate", verbosity=0)
    with make_server(
        "127.0.0.1", 0, get_wsgi_application(), handler_class=Quiet
    ) as server:
        print(server.server_port, flush=True)
        server.serve_forever()
