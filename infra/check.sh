#!/bin/sh
set -eu
uv sync --locked
.venv/bin/python infra/configure.py
docker compose up -d --wait --wait-timeout 90
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/mypy .
.venv/bin/pytest -q
.venv/bin/python manage.py test app
