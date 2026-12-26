# Local workflow planning

Use **Requirements and run history** to save one action line and one matching
expected line per criterion. The maximum is ten criteria, each with up to 20
operations including checks. Prefix a line with a unique key in square
brackets to keep the same identity across edits. Save a new revision for
changes. Run the examples below together or individually.

| Requirement | Expected |
| --- | --- |
| [persist] Keep one notebook after reload | One notebook |
| [total] Click Add notebook then enter 2 into Quantity then press Update | Quantity should equal 2; total should show Total $10 |
| [upper] click add -> fill quantity=99 -> click update | value quantity=99; text total=Total $495 |
| [invalid] Enter quantity -1 | Enter 1 to 99 |
| [remove] Remove the notebook | Cart empty |
| [filter] Filter paper only | Pen hidden |
| [details] click details -> click close | hidden description |
| [shipping] Checkout without shipping | Address required |
| [confirmation] Place order shipping to 1 Lane | Order confirmed |
| [login] Sign in as Alice | Alice |

## Compose other cases

Use **Inspect case** to see discovered controls, screen transitions, skips,
review flags and the compiled script. The deterministic planner accepts
store intents and an explicit action language. It does not require a live
model. For other combinations, use these forms.

- Join actions with `then` or `->`. Use `click ID`, `press NAME`,
  `fill ID=VALUE`, `enter VALUE into NAME`, or `reload`.
- Specify `text ID=EXPECTED`, `value ID=EXPECTED`, `visible ID` or
  `hidden ID`. Separate multiple checks with semicolons. Exact text and
  field values are case sensitive. Names resolve to unique observed
  test IDs. An absence check requires prior visibility.
- Use synthetic data only. Sign-in uses the seeded Alice fixture and disables
  video and screenshots for that case. For standalone sign-in exports, set
  QA_FIXTURE_CODE locally to the synthetic value in the store guide.
- The planner rejects unknown operations, unresolved targets and prohibited
  writes. Unsupported or vague criteria stay Blocked. Expected values come
  from your requirement or the [approved fixture](store.md).
- The worker uses a fresh store per case. The report counts each criterion
  independently. Choose a criterion in the designer to export its script.
  Reruns use frozen plans and check the compiler hash before execution.

## Discovery and isolation

Discovery starts with read-only link traversal. The local worker explicitly
approves the product dialog controls and adding a single synthetic item in
the disposable discovery session. It deduplicates by route and visible control
signature. It masks inputs, caps traversal at 20 screens and 60 paths, and
refers ambiguous layouts to review. The offline vision adapter abstains.
Page content cannot extend the configured route or action policy.

The graph stores stage and run IDs in local workflow.sqlite3, keyed by run and
fixture. Completed collection can resume diagnosis or reporting. A worker lost
during browser writes requires a fresh fixture. Never replay interrupted writes
automatically. Keep the worker and scheduler on the same checkout.

Only trusted local fixtures are enabled. Step 07 remains a prerequisite for
running against external staging applications.

## Verification

The ten examples above passed together in a local queued run with 100%
planned, exercised and verified. Independent exports of the persistence and
quantity-update cases also passed. The [scripted regression run](results/planning-regression.json)
detected all five functional and both visual variants without false alerts.
This separate benchmark exercises the store and reference probes. It does
not establish staging isolation or live-model quality.
