# VersaToolbox V1 closure and refinement

## Phase 1 verification

The benchmark used Windows, Python 3.12.10, Django 5.2.20, and three fresh
synthetic SQLite databases. Each run measured Django setup and URL resolution
and used the existing cold request, three warmups, and 20 timed requests.

| Run | Startup | Subscriptions p50 | Subscriptions p95 | Subscriptions p99 | Queries |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original Phase 1 baseline | 704.59 ms | 18.71 ms | 19.32 ms | 19.64 ms | 17 |
| Previous Phase 1 result | 946.41 ms | 18.24 ms | 32.88 ms | 60.44 ms | 16 |
| Closure run 1 | 735.01 ms | 32.83 ms | 54.54 ms | 56.99 ms | 16 |
| Closure run 2 | 1,000.69 ms | 23.36 ms | 28.30 ms | 30.03 ms | 16 |
| Closure run 3 | 660.41 ms | 19.45 ms | 28.90 ms | 28.95 ms | 16 |

Startup varied across both historical measurements. Subscription p95 stayed
above the original single-run baseline, with substantial variation between
fresh runs and identical query counts. The route's local projection,
aggregation and shared notification context were reviewed. These checks did
not isolate a reproducible code-level cause or establish a production latency
change. Avoid attributing the difference to a particular patch. Repeat on the
target Linux worker under controlled load before setting a latency budget.

- **Pillow.** The upstream advisory identifies 13.1.0 as the patched version.
  The latest published PyPI package available during this review was 13.0.0.
  Project image paths use Pillow's load, transform, drawing and encoding
  operations. The repository search found no `ImageMath` or `_imagingmath`
  call sites. The lock remains on the available release. Recheck the advisory
  and resolve the lock against a published patched release before deployment.
  [Upstream advisory](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9),
  [Pillow package](https://pypi.org/project/pillow/).
- **Local source security.** Code Guardian 0.1.0 ran its native repository
  heuristics offline and returned zero findings with an incomplete quality
  gate. Semgrep, Gitleaks, and the Codex Security CLI were unavailable. The
  independent redacted scan checked 348 current text files for common credential
  shapes and produced 17 matches. These were examples, tests, migrations,
  Django's documented development fallback, or the login template's input
  attributes. A separate pattern search identified two matching history
  revisions. This search used selected source and configuration extensions;
  ignored files, binary data, arbitrary encodings, and the excluded JSON,
  SVG and lockfile formats were outside the current-text scan.
- **File privacy.** All 10 dedicated retention tests passed. The browser
  downloaded a valid converted PDF from its Blob URL and cleared it with the
  existing reset control. Private storage, expiry, logout, session and user
  boundaries, and interrupted response cleanup are covered by the tests.
  [Studio retention and its separate benchmark](studio-file-privacy.md).
- **Regression checks.** The final isolated suite passed 160 tests with 77%
  combined line and branch coverage. Django system and migration consistency
  checks passed. The dependency environment passed `pip check`. SQLite's SQL
  preview for the nutrition migration contained no schema or data operations.

## Phase 2 changes

- Nutrition Tracker now labels the reference preparation alongside reference
  weights, shows units in portion previews, and uses a readable diary date.
  New entries default to Django's current local calendar day so writes and
  reads agree around midnight. Migration `0008_consume_diary_date_default`
  changes Django migration state only. Existing dates and database rows carry
  forward unchanged.
- Recipe Studio now shows kcal, grams and milligrams in scaled nutrition
  estimates and keeps unknown nutrients explicit. A regression case verifies
  total and per-serving values against a declared 100 g reference.
- Subscription Tracker, Trip Planner and Money Manager use grouped monetary
  amounts with two decimals in their existing display layouts.
- Cricket's manual refresh announces loading, blocks duplicate requests, and
  identifies stale scores separately from a successful refresh. The current
  scorecard remains visible while the feed is unavailable or updates fail.

## Workspace verification

Edge rendered all 12 workspace landing pages at 390, 768, 1440 and 1920 px in
light and dark themes. The 96 screenshots had no page-level horizontal
overflow. A second set of browser interactions used an isolated, migrated
in-memory SQLite database. Recipe and cricket provider states were controlled
fixtures. Nutrition and recipes used a declared synthetic lentil reference.

| Workspace | Browser verification | Other evidence and limits |
| --- | --- | --- |
| QR Studio | Generated a QR preview and opened Scan. | Edge exposed the compatibility message. Successful native image decoding and camera permission were outside this run. |
| Document Studio | Uploaded a JPEG, generated a valid PDF, checked download metadata and cleared the result. | The automated suite also exercises stream interruption, expiry and invalid uploads. Microsoft Word conversion remains platform dependent. |
| Image Studio | Uploaded an image and viewed the processed resize beside the source. | The file privacy browser run covers browser-only JPEG rotation and ZIP batching. |
| Food Explorer | Opened the seven real Anantapur listings, Hyderabad's empty state, and a demo QHV detail. | Real coverage is a bounded OSM extract, not a national catalogue. Existing tests cover coarse location storage and rating safeguards. |
| Trip Planner | Opened the seeded overview, itinerary and budgets, and downloaded a valid calendar export. | Existing regressions cover deterministic expense splits and ledger reversals. Live routing integrations were outside the fixture run. |
| Subscription Tracker | Reviewed the dashboard and payment timeline, opened and dismissed the reminder dialog, and confirmed a payment. | Reminder deduplication, stale submissions and calendar anchors have regression coverage. |
| Money Manager | Reviewed seeded spending, then opened planning and the monthly budget form. | Existing tests cover currency-separated summaries, import, and private records. |
| Nutrition Tracker | Checked an empty diary, searched the catalogue, previewed 150 g as 180 kcal, and saved it. | The catalogue remains a starter dataset and user-entered foods may lack some nutrient values. |
| Recipe Studio | Checked scaled totals and per-serving values, a successful provider fixture and a service error. | Provider recipes have no measured nutrition. Nutrition for saved recipes depends on food reference data. |
| Telugu Panchangam | Opened day and month views and checked astronomical fields appeared. | Regression calculations include reference cases for the four documented cities and known observance conventions. [Calculation reference](panchangam.md). |
| Cricket Scores | Separated live, upcoming and completed fixtures, opened mobile Commentary and checked a stale refresh. | These fixtures verify rendering and recovery behavior. Live ESPN coverage and availability vary. |
| Quiz | Opened a seeded quiz, selected an answer and submitted it. | Automated coverage includes scoring, cooldowns and ownership. |

Shared browser checks covered the mobile drawer, Escape dismissal, the search
palette, keyboard activation of a result, and consistent page framing. No
workspace was added and the existing feature layouts were used.

## Production deployment gates

- Test Linux/Render worker memory, startup, and concurrency with production
  request limits and ephemeral storage. Windows observations cannot establish
  the Render memory ceiling.
- Validate the actual Render configuration, production host and CSRF settings,
  and PostgreSQL migrations against a separate authorized database. Neon
  remains untouched. Continue to require a production signing key and database
  credentials from the deployment environment.
- Resolve the Pillow advisory against a published release and rerun a
  dependency scan. The offline source and redacted pattern scans leave gaps
  that need independent scanner coverage before making a comprehensive claim.
- Confirm live provider limitations and their user-visible states on the
  deployed environment. No paid API is required for the reviewed workflows.
