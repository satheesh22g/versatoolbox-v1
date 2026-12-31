# VersaToolbox V1 Phase 1 engineering audit

Scope is frozen at 12 workspaces. All verification used local SQLite databases
or a read-only source copied into temporary storage. The tracked database was
unchanged. No production connection, deployment, data migration, or Git
history mutation was performed.

## Inventory and prioritized findings

The repository is a Django modular monolith. Routes join the shared registry,
shell, account/admin support and request-time notifications. Feature areas
cover QR, documents, images, subscriptions, trips, food discovery, expenses,
nutrition, recipes, Panchangam, cricket, and quiz. The historical quote and
extraction migration paths remain installed. The review covered these app
boundaries, route registrations, active models/migrations, templates and
assets, external integrations, dependency graph, CI and deployment settings.
Negative results reflect code inspection and regression coverage, rather
than a penetration-test or exhaustive source scanner.

| Severity | Confirmed issue and evidence | Remediation / residual risk |
| --- | --- | --- |
| High | `pyproject.toml` pinned Django 5.0 and old image, TLS and parser packages. | Django 5.2.20 and published patches installed. The final dependency scan retains one Pillow advisory below. |
| High | `utility/settings.py` bounded parsed upload data but multipart file contents could be spooled before endpoint validation. | Reject oversized declared multipart bodies before parsing. Existing byte, dimension and page limits remain. Deployment must also bound HTTP bodies and worker runtime, particularly if an upstream already buffers them. |
| High | `convertor/views.py`, `convertor/pdf_studio.py`, `extract/services.py` could call MuPDF from concurrent request threads. The library documents that this is unsupported. | Serialize native PDF operations in each process, reduce raster copies, and use private temporary output for PDF rewrites. Keep one synchronized worker initially. [PyMuPDF concurrency documentation](https://pymupdf.readthedocs.io/en/latest/recipes-multiprocessing.html) |
| High | Historical settings contain a literal Django signing key. | No value was printed. The current production configuration requires a separate strong key and rejects wildcard hosts. Rotate the key if any environment ever used a historical value. Rotation is an operator action and was not performed. |
| Medium | `food_explorer/views.py` and `static/js/food-explorer.js` generated coordinate-bearing search URLs. | Browser submits coordinates by CSRF-protected POST. Only a rounded center is retained in an HTTP-only browser session cookie scoped to Food Explorer. Generated links omit coordinates. Legacy manually entered coordinate URLs can still appear in upstream logs; use path-only access logging. |
| Medium | The anonymous contact endpoint had no application throttle; MealDB-provided links were rendered directly and retries could honor arbitrary retry delays. | Contact submissions now have a per-process throttle. Recipe responses are bounded, redirects rejected, and user-facing URLs restricted to HTTP(S). Proxy IP policy and shared external abuse controls remain deployment concerns. |
| Medium | Expense overview loaded graphs, recurring entries and prior-year aggregates it never displayed; header reminders made two reads; monthly Panchangam recalculated immutable calendar rows. | Section-specific queries, one notification summary read, and a bounded 16-entry monthly cache. Public and owner-scoped paths retained. |
| Medium | No PostgreSQL driver, verified TLS setup or production static serving in the local project. | Added explicit opt-in Psycopg setup with hostname verification and pooler-compatible connection settings, plus WhiteNoise and CI static collection. PostgreSQL execution remains unverified. |
| Low | Repeated transitive pins, dormant ASGI-related packages in the manifest, duplicate requirements, and a disconnected timezone scratch script. | Removed unused direct packages, requirements.txt and timezone.py. Preserved the ASGI entry point and migration history. |

No new authorization bypass was confirmed in reviewed owner-filtered money,
subscription, trip, nutrition, and Food Explorer flows. Admin actions and
private report access remain authenticated and role-gated. Existing unique
constraints and transaction scopes remain in place for payments, reminders,
ratings, and linked financial records. Database races on PostgreSQL were
not load-tested. Anonymous throttling uses peer IP without trusting inbound
forwarding headers, so reverse-proxy deployments should validate how anonymous
clients are bucketed.

## Dependencies and tests

- Windows Python 3.12.10 was exercised. Poetry constrains the supported
  application environment to Python 3.11–3.12, the local CI matrix.
- Django 5.0 → 5.2.20. Locked packages 67 → 53, direct runtime declarations
  49 → 16. DRF, Requests, urllib3, Pillow, PyMuPDF, scikit-learn, certificate
  bundle, SQL parser, development and other transitive fixes were installed.
  Psycopg and WhiteNoise are the deliberate additions. Poetry is authoritative.
- pip-audit checked the complete final lock (53 version pins covering both
  runtime and development packages). One advisory remained,
  CVE-2026-137940 on Pillow 13.0.0. No patched PyPI release was available
  during verification. The application does not call the affected ImageMath
  operations. Monitor the upstream release. This is not a clean audit.
  [Pillow advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)
- 143 baseline tests passed; 148 final tests passed. System checks and
  migration consistency passed. Expanded application coverage is 80.61%
  statements and 59.65% branches. Matched files measured 81.39% → 79.44%
  statements and 59.13% → 58.31% branches. Overall coverage improvement
  is therefore not claimed. The raw baseline and final coverage reports are available with the benchmark artifacts. The old configuration excluded Subscription
  Tracker, Trip Planner and Food Explorer. Tests and migrations are excluded
  in the expanded report. Historical migration deprecations remain.
- A read-only SQLite copy was migrated with existing user, spending,
  nutrition and quote row counts unchanged. Production-like SSL configuration
  and collected static serving were checked locally. Django deployment checks
  emitted HSTS subdomain/preload warnings only. Those options require control
  over the destination domain. Edge smoke-tested real/demo Food Explorer,
  mobile/desktop themes, and location grant/denial without coordinates in URLs.

## Matched performance measurements

Run `poetry run python -m scripts.phase1_benchmark`. Both runs use equivalent
synthetic SQLite fixtures, same workstation, a cold request, three warmups
and 20 timed requests per workload. CPU values are process CPU milliseconds
for the 20 timed requests. p99 is the last observation at this sample size.
Native memory is the process high-water mark, not summed per-request memory.
The four-thread run mixes PDF, image, nutrition and monthly Panchangam.
Neither sample measures Linux or Render network and CPU limits.

| Workload | Cold ms before → after | p50 ms | p95 ms | p99 ms | Queries | CPU ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Authenticated home | 61.95 → 64.78 | 14.67 → 14.29 | 18.76 → 16.50 | 20.30 → 16.63 | 15 → 14 | 296.88 → 281.25 |
| Money Manager | 31.31 → 29.63 | 25.47 → 21.60 | 26.99 → 27.40 | 30.73 → 28.56 | 24 → 19 | 515.62 → 406.25 |
| Nutrition | 33.73 → 32.82 | 21.11 → 20.82 | 23.99 → 22.52 | 24.52 → 23.44 | 18 → 17 | 437.50 → 406.25 |
| Subscriptions | 24.72 → 25.88 | 18.71 → 18.24 | 19.32 → 32.88 | 19.64 → 60.44 | 17 → 16 | 359.38 → 406.25 |
| Trips | 29.19 → 26.56 | 19.62 → 19.23 | 28.48 → 21.15 | 47.38 → 21.43 | 22 → 21 | 375.00 → 390.62 |
| Food Explorer | 34.01 → 33.30 | 22.45 → 22.70 | 24.34 → 23.83 | 25.71 → 25.29 | 17 → 16 | 421.88 → 453.12 |
| Panchangam month | 184.50 → 199.89 | 77.28 → 18.01 | 93.24 → 20.84 | 105.88 → 21.03 | 15 → 14 | 1593.75 → 359.38 |
| Image resize/encode | 61.45 → 44.87 | 47.80 → 43.83 | 54.30 → 45.10 | 66.51 → 45.31 | 0 → 0 | 937.50 → 859.38 |
| Six-page PDF raster ZIP | 25.17 → 23.75 | 20.99 → 18.40 | 21.73 → 21.93 | 21.90 → 22.28 | 0 → 0 | 421.88 → 375.00 |

Startup including URL resolution was 704.59 → 946.41 ms. Native high-water
mark after the sequential file workloads was 138.2 → 144.0 MiB. The mixed run
was 400.88 → 335.81 ms wall, 562.50 → 515.62 ms process CPU and
152.5 → 153.1 MiB peak. Measured tail latency for subscriptions regressed
despite one fewer query. This single-run comparison does not establish an
overall speedup or prove increased capacity.

## Storage, deployment and remaining gates

Tracked SQLite is 327,680 bytes; private local media was 20,891 bytes; local
backups totaled 245,760 bytes. The SQLite build lacks dbstat, so per-index
physical sizes were unavailable. Static files total 95,294 bytes across
12 files, unchanged. Initial source inventory measured 6,829 Python lines;
the final inventory measured 7,012 including the reproducible benchmark and
new defensive paths. These local sizes are far below the stated 1 GB allowance
but do not project PostgreSQL storage, growth or WAL.

For eventual deployment, set VERSATOOLBOX_DATABASE_POOLED_URL explicitly from the
approved Neon connection details. There is no automatic cloud connection.
The parser enforces certificate and hostname verification using libpq system
roots, accepts the Neon ordinary URL format, and disables server-side
cursors for transaction pooling. Keep it unset for SQLite. Verify full
PostgreSQL migrations, concurrent writers, currency/date semantics and
pooler behavior on an isolated PostgreSQL database before touching real data.
Local PostgreSQL and container tooling were not available in this environment.

Render Free provides 512 MB RAM and 0.1 CPU and can spin down. The measured
Windows process footprint fits below that nominal memory limit for these
fixtures, but neither Linux hosting nor maximum-size simultaneous uploads
were validated. Begin future staging with one synchronous Gunicorn worker,
path-only access logs, bounded inputs and collectstatic. Recheck startup,
low-CPU latency, and memory at limits before increasing concurrency.
Keep ephemeral uploads separate from persistent private media. Private
report attachments still use local media storage, which is not durable on
Render Free. Microsoft Word conversion also remains unavailable on Linux.
The ₹0 target and Singapore connectivity were not tested or guaranteed.
[Render compute plans](https://render.com/docs/compute-plans) ·
[Render Free limits](https://render.com/docs/free) ·
[Neon pooling](https://neon.com/docs/connect/connection-pooling)

Phase 2 engineering gates are isolated PostgreSQL migration and contention
tests, Render-like CPU/memory load checks at upload limits, persistent media
planning, and stronger authorization/error-path coverage in account views
and newer workspaces. No future workspace was implemented.

Main files changed include dependency and CI configuration, Django settings,
multipart upload guard, image and PDF processing, Food Explorer view and
location script, reminder context, expense view, Panchangam view, provider
recipe view, regression tests and the benchmark harness.

The lock audit used pip-audit 2.10.1 in a separate environment. Reproduce by
exporting every Poetry lock entry as name==version (including platform and
developer entries) and running pip-audit --disable-pip --no-deps -r on that
pin list. No separate Bandit or Gitleaks scan was run. The repository history
inspection was limited to signing-key changes and common credential patterns,
without printing values. The recipe provider response and URL protections
were verified locally, without confirming live TheMealDB behavior.

## Studio temporary file retention

See [Studio file privacy and deployment](studio-file-privacy.md) for ephemeral
scratch configuration, limits, the cleanup command, and verification results.

