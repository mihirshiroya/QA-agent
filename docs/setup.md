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
