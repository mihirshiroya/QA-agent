# Autonomous QA Agent

Run a repeatable notebook-cart check against a disposable Django store.
Inspect expected and observed values, download private evidence, approve
a visual baseline, and review issues. Only the local fixture is enabled.
Plan up to ten [independent criteria](docs/planning.md) from store intents or ordered actions and explicit checks.

## Run the demo

On the cloud machine, from the repository root, run

    sh infra/demo.sh

Requires Docker Compose v2, uv, Chromium and FFmpeg. This generates local
configuration, starts PostgreSQL, Redis and MinIO, migrates, and runs a new
project with an unusable login. A passing demo prints 100% for all three
coverage metrics. To own a project in the UI, create a local account with
`.venv/bin/python manage.py createsuperuser`, then run
`sh infra/demo.sh --user YOUR_USERNAME`.

## Walkthrough

1. Start the UI with `.venv/bin/python manage.py runserver 127.0.0.1:18760 --noreload`.
   In a separate terminal start `QA_LOCAL_DEMO=1 .venv/bin/python -m app.worker`.
   Only use this flag for trusted fixture code on a local development host.
2. Sign in and open a project, then **Requirements and run history**.
   Save “Keep one notebook after reload” and expected “One notebook”.
   Click **Run latest revision**. The worker uses a fresh in-memory database.
   Unsupported inputs such as “cart works” are blocked. See the [workflow examples](docs/planning.md) for filtering, checkout, dialogs and multi-step tests.
3. Open the run. Inspect both checks before and after reload. Review the
   screenshot, video, JSON assertion trace and candidate image. The visual
   review is separate from the functional verdict. Owners approve baselines.
4. **Inspect case** exports a zip. Extract into a private directory, install
   the included requirements and run `python case.py` against the
   [local demo store](docs/store.md) on port 18761. Run only against this fixture.
5. Import historical results to inspect the [example failure](docs/results/B.json).
   Use **Issues** on the project page to review matches. Historical manual
   cases lack the current compiled plan. Save a new revision to run one.

## Validation

Run `UV_CACHE_DIR=/tmp/qa-uv sh infra/check.sh` for lint, types, browser,
service and Django tests. Run `sh infra/demo.sh --queued` with the worker
running for the full outbox path. See [launch gates](docs/LAUNCH_GATES.md),
[setup](docs/setup.md), and [progress](PROGRESS.md).

## Optional integrations

The GitHub App requires a server-side QA_GITHUB_APP_ID, QA_GITHUB_KEY_PATH
and QA_GITHUB_INSTALLATION_ followed by the numeric project ID. Assign only
the repositories authorized for that project. The picker lists up to 100.
A temporary installation token requests read-only contents and is revoked
after lookup. Disconnect forgets the selection. Revoke installation access
in GitHub separately. A selected SHA does not prove a deployed build.

The optional `.venv/bin/python -m runner.live_eval` sends only a synthetic
requirement and schema to OpenAI, using OPENAI_API_KEY and QA_EVAL_MODEL.
It can incur charges. It evaluates plan validity separately from local tests.
Keep credentials outside the checkout.
