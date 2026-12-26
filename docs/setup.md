# Local development

Start Docker with Compose v2 and install uv (tested with 0.13.9).
From the repository root run `sh infra/check.sh`. This installs Python 3.12
dependencies from uv.lock, generates local passwords in .env only if missing,
waits for services, then runs Ruff, strict mypy and pytest. Alternatively, fill
both fields in .env.example in a private .env before first startup.

PostgreSQL (postgres, 5432), Redis (6379) and MinIO (qaadmin, 9000)
bind to loopback. The pinned legacy Bitnami MinIO image is for isolated
development only and receives no updates. Never use production data here.

Use `docker compose ps` to inspect health, `docker compose down` to stop
while retaining volumes, and `docker compose up -d --wait` to restart.
Keep .env with the volumes since PostgreSQL initializes its password once.

## Django development

After checks run `.venv/bin/python manage.py migrate`, then
`.venv/bin/python manage.py createsuperuser` for a local account.
Start with `.venv/bin/python manage.py runserver 127.0.0.1:18760 --noreload`.
Sign in, create a project using the origin in [the store guide](store.md)
and non-secret reference names, then open history and import demo results.
Only the local origin is enabled.

## Runner status

Run `sh infra/check-runner-host.sh` to verify that a disposable non-root
container actually receives its requested cgroup v2 limits. A successful
check alone does not authorize staging execution. The private API currently
has no production supervisor. Keep staging disabled until a disposable
sandbox with network restrictions and job timeouts passes integration tests.

## Cloud refresh

After restoring a snapshot, run `sh infra/cloud.sh`, then
`docker compose up -d --wait` and `.venv/bin/python manage.py migrate`.
The web server and the single local worker must be restarted as described
in the README. The worker includes Celery beat. Running multiple schedulers
is unnecessary. The private runner API is independent and remains disabled.
