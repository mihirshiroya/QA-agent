# Autonomous QA Agent


- [x] **Step 01: Repository and tooling**
  - [x] 01.1 Create the folder layout above and initialize git.
  - [x] 01.2 Set up Python with pinned dependencies and a lock file.
  - [x] 01.3 Add Docker Compose for PostgreSQL, Redis and MinIO, with health checks.
  - [x] 01.4 Add linting, type checks, pytest and a CI workflow.
  - [x] 01.5 Add .env.example without real secrets, a .gitignore and short setup instructions.

  - Fresh clone of 08e6f70 passed sh infra/check.sh with new credentials and volumes. All three services healthy, Ruff and strict mypy clean, three read/write tests passed. CI uses the same command.
- [x] **Step 02: Demo store (ground truth)**
  - [x] 02.1 Build catalog, cart, sign-in and checkout simulation with accessible names and test IDs.
  - [x] 02.2 Add a reset command, seeded accounts, isolated fixture IDs and a build identifier.
  - [x] 02.3 Write ten criteria with expected values: sign-in, invalid input, catalog filters, cart addition, quantity change, persistence, removal, totals, required shipping fields, order confirmation.
  - [x] 02.4 Add five independent defect switches: lost cart, wrong totals, broken removal, ignored filters, missing validation.
  - [x] 02.5 Add two visual variants: clipped button and misaligned price.
  - [x] 02.6 Keep switches and answer keys where the agent cannot read them.
  - tests/test_store.py verified two resets and ten expectations across clean and seven isolated variants. Full suite 12 passed.

- [x] **Step 03: Prove browser verification**
  - [x] 03.1 Write a Playwright test: add a notebook, check product and quantity one, reload, check both again.
  - [x] 03.2 Use role, label and test ID locators with waiting assertions, never fixed sleeps.
  - [x] 03.3 Record step times, expected, actual, screenshots, trace and video (close the context before collecting video).
  - [x] 03.4 Make browser or fixture failures report Error, not Fail.
  - [x] 03.5 Run clean, faulty and repaired builds; save three result files and the script hash.
  - docs/results shows Pass, post-reload Fail, Pass and TargetClosedError with identical script hashes.

- [x] **Step 04: Projects, roles and access (Q01)**
  - [x] 04.1 Configure Django auth with owner, editor and viewer roles.
  - [x] 04.2 Add project setup with verified origin (D2), fixture references and secret references.
  - [x] 04.3 Scope every query and view by membership.
  - [x] 04.4 Test that another project's user cannot read by guessing IDs.
  - Django PostgreSQL access tests cover the local origin allowlist, three roles and outsider 404s. External verification is not enabled.

- [x] **Step 05: Test history data model (Q06, part)**
  - [x] 05.1 Add RequirementRevision and Criterion (stable key, expected outcome, priority).
  - [x] 05.2 Add CaseRevision mapped to Criterion with assertion ID, plan JSON, script hash and compiler version.
  - [x] 05.3 Add Run, Attempt and StepResult, plus a run snapshot of criteria IDs, build, fixture version and browser image digest.
  - [x] 05.4 Add Artifact, Baseline, Issue, RunEvent and AuditEvent.
  - [x] 05.5 Add requirement entry, run list and run detail pages; import the Step 03 results.
  - PostgreSQL migration and history tests passed. Four browser results imported, original report unchanged after revision. Host Chromium has no container digest.

- [x] **Step 06: Contracts, verdicts and metrics**
  - [x] 06.1 Define versioned job, event and result schemas in contracts/.
  - [x] 06.2 Implement statuses: Pass, Fail, Error, Blocked, Cancelled, Skipped, Flaky, Needs review.
  - [x] 06.3 Implement run status rules (D4). Fail then passing retry = Flaky. Missing visual baseline = Needs review.
  - [x] 06.4 Implement Planned, Exercised and Verified over the frozen criteria; N/A when the total is zero.
  - [x] 06.5 Table-driven tests: empty suite, partial run, duplicate mappings, mixed retries.
  - Parametrized verdict tests passed including partial results and mixed retries. Ten criteria produced 80/70/50 percent.

- [ ] **Step 07: Isolated runner**
  - [ ] 07.1 Wrap the harness in FastAPI: POST /internal/jobs, GET and DELETE /internal/jobs/{id}.
  - [x] 07.2 Verify signature, expiry and scope; accept a known test ID only.
  - tests/test_api.py covers signed POST, GET and DELETE using a recorder. Without a supervisor the API returns 503. sh infra/check-runner-host.sh observed 4 CPUs and 32 GiB instead of 0.5 CPU and 128 MiB. No staging execution.
  - sh infra/check-sandbox.sh passed non-root, no capabilities, loopback-only networking and forced termination in an offline disposable container. Browser egress and resource quotas remain unverified.
  - [ ] 07.3 Run each job in a disposable non-root sandboxed container managed by a trusted supervisor.
  - [ ] 07.4 Enforce CPU, memory and time limits.
  - [ ] 07.5 Enforce egress rules covering redirects, subresources, internal services and metadata endpoints.
  - [ ] 07.6 Separate the control channel from the browser network.

- [ ] **Step 08: Queue, APIs and live dashboard (Q05, Q06)**
  - [x] 08.1 Create Run and outbox record in one transaction; dispatch to Celery with IDs only.
  - [x] 08.2 Use a unique job key and claim attempts atomically.
  - [x] 08.3 Add POST /api/projects/{id}/runs (idempotency key, 202), GET /api/runs/{id}, /events?after=N, POST /cancel and /rerun.
  - [x] 08.4 Add heartbeats and lease expiry; mark lost attempts interrupted and require a fresh fixture before repeating writes.
  - [x] 08.5 Build the HTMX dashboard, polling every 2 s: counts, elapsed time, current step, build filter, cancel.
  - Django tests exercise idempotency, duplicate claims, event cursor, lease expiry and queued cancellation. Redis and Celery delivered the disposable local run. All four assertions passed. Chromium UI test verified sign-in, polling, cancellation and filtering.

- [ ] **Step 09: Evidence and retention (Q07)**
  - [x] 09.1 Upload screenshots, video and trace with digest, scope and expiry.
  - [x] 09.2 Serve them through short-lived authorized links.
  - [ ] 09.3 Suppress capture around sensitive steps and discard what cannot be safely kept.
  - [x] 09.4 Show expected, actual, failing locator and timeline; label missing or expired artifacts.
  - [x] 09.5 Add scheduled deletion and a seeded-secret leak test.
  - MinIO round trip, outsider denial, sensitive upload suppression, expiry and purge tested. Raw Playwright archives stay private and are excluded from reports.

- [x] **Step 10: Screen and workflow discovery (Q02)**
  - [x] 10.1 Crawl breadth-first; deduplicate by route plus visible control signature; keep dialogs and states.
  - [x] 10.2 Collect roles, names, stable IDs, form constraints and masked screenshots.
  - [x] 10.3 Store edges: source screen, action, destination.
  - [x] 10.4 Enforce read-only default, write policy, host checks, budgets and a skip log.
  - [x] 10.5 Add the model adapter with a fake provider; use vision only for ambiguous masked screens.
  - Real Chromium found all three routes and cart edges, skipped the injected link and forms, and left the cart empty. Chromium also verified modal open and close, populated cart, budget enforcement, and rejection of an invented vision suggestion. The offline vision adapter abstains and flags ambiguous screens for review.

- [x] **Step 11: Planning, compiling and the agent graph (Q03, Q04, Q05)**
  - [x] 11.1 Split requirements into identified criteria; block vague ones and name the missing input.
  - [x] 11.2 Define a strict Pydantic plan schema: criterion IDs, fixture, preconditions, actions, observed control IDs, typed assertions.
  - [x] 11.3 Validate plans; reject unknown fields or ops, missing checks, unseen targets and forbidden writes. One correction, then Blocked.
  - [x] 11.4 Compile with fixed templates and safely serialized data; export script, fixture manifest and pinned dependencies. Edits create a new revision.
  - [x] 11.5 Build the LangGraph flow with checkpoints by run ID and recorded model and prompt versions.
  - [x] 11.6 Build the test designer: screen map, criteria, cases, code, blocked reasons.
  - Local LangGraph execution supports structured action sequences, multiple criteria, dynamic target resolution, pinned reruns and SQLite checkpoints. Tests cover mixed verdicts, replay without replanning and recovery after collection. The queued notebook run and exported script passed independently.

- [x] **Step 12: Diagnosis, coverage and reports (Q08, Q09) — local reference case**
  - [x] 12.1 Compute verdicts before any diagnosis call.
  - [x] 12.2 Send only a sanitized summary; require category (product, test, data, infrastructure, unknown), cited step IDs, cause, check and uncertainty.
  - [x] 12.3 Reject invented evidence IDs; fall back to fixed text if the model fails.
  - [x] 12.4 Build the criterion matrix, HTML report and versioned GET /api/runs/{id}/report.
  - [x] 12.5 Show gaps, failed and untested criteria first, history, timing and expiry.
  - Failure and history reports tested with the provider off. Timeout and fabricated citations fall back to fixed text.

- [ ] **Step 13: Visual regression (Q10)**
  - [ ] 13.1 Pin viewport, fonts, image, timezone, locale and data; disable transitions; mask approved regions.
  - [x] 13.2 Compare PNGs deterministically; start at 0.1% changed pixels, record the threshold, flag size changes.
  - [x] 13.3 Build baseline / candidate / diff view.
  - [x] 13.4 Require reviewer approval with history; keep baselines until replaced.
  - Ten unchanged Chromium captures were identical. Clipping changed 5.26% and price displacement 0.305%. Viewport, locale, timezone and font are fixed. Browser image remains unpinned.

- [ ] **Step 14: Issues and GitHub (Q11, Q12)**
  - [x] 14.1 Fingerprint by project, criterion, assertion and category; reviewer confirms matches.
  - [x] 14.2 Add prefilled issues with severity, owner, steps and evidence.
  - [x] 14.3 Open → In progress → Ready for retest → Verified, with reopen and reasoned dismissal.
  - [x] 14.4 Require a passing rerun of the affected revision to verify.
  - [ ] 14.5 Add read-only GitHub App: repository picker, branch to commit, short-lived tokens, disconnect.
  - [x] 14.6 Label a commit "selected" unless trusted build metadata verifies it.
  - Two failures linked to one issue. Wrong and incomplete reruns rejected. Passing repair, reopen and disconnect tested. GitHub lookup mocked pending credentials.

- [ ] **Step 15: Evaluate and package**
  - [x] 15.1 Run the benchmark from clean fixtures; save outcomes, model versions, cost, p50 and p95, misses and false alerts.
  - [ ] 15.2 Test worker loss, Redis restart, storage failure, model timeout, redaction, cross-project access, expiry and database restore.
  - [ ] 15.3 Run browser tests with a model stub in CI, plus a separate live-model evaluation.
  - [x] 15.4 Write setup docs, a one-command demo, an example report and a short walkthrough.
  - [x] 15.5 Record every launch gate as met or unmet in docs/LAUNCH_GATES.md.
  - 26 pytest and 9 Django tests passed. Recovery checks restored synthetic PostgreSQL data and Redis state. Worker lease loss and storage failure simulated. No live-model or hosted CI result claimed.
