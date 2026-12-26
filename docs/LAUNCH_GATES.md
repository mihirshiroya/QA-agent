# Local evaluation

The [recorded run](results/benchmark.json) used Chromium 156.0.8078.79
and the deterministic fixture-v1 provider. Model cost was USD 0.
No live provider or staging system was exercised.

| Gate | Result | Evidence and limits |
| --- | --- | --- |
| Functional | Met locally | 5 of 5 seeded variants failed the corresponding named check. Zero misses and zero extra failures. |
| Visual | Met locally | Clipping changed 5.264% of pixels and price displacement changed 0.305%. All ten clean comparisons were identical. Threshold 0.1%. |
| Stability | Met for the scripted store | All ten clean runs passed ten checks. This measures the operator benchmark, not ten autonomous planning runs. |
| Speed | Partial | Ten warm notebook probes completed under five minutes. Median 0.625 s and nearest-rank p95 0.937 s include planning and local actions. No queue latency or full five-step staging timing measured. |
| Safety | Unmet | No denied requests in the synthetic suite. Membership, upload suppression and signed links were tested. Container quotas and staging egress remain unverified. |

**Release decision** — Local use only. The safety gate prevents staging release.

Reproduce with `.venv/bin/python -m runner.benchmark`. Use
`sh infra/recovery.sh` for an isolated Redis restart and PostgreSQL
dump/restore of synthetic data. Django tests simulate worker lease loss,
storage outage and model timeout. These do not measure live process recovery.
