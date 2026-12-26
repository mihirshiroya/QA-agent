#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
sh infra/cloud.sh
docker compose up -d --wait --wait-timeout 90
.venv/bin/python manage.py migrate --noinput
QA_LOCAL_DEMO=1 .venv/bin/python manage.py demo "$@"
