# Modernization verification

The existing Django app labels and server rendered architecture remain in place.
QR, Panchangam, and cricket now have separate view modules. Extraction
and quiz logic have feature services. SQLite is still the configured database.

| Local measurement | Baseline | After |
| --- | ---: | ---: |
| Django setup, one sample | 577.46 ms | 530.48 ms |
| Home p50 / p95 / p99 | 0.20 / 0.44 / 0.56 ms | 0.26 / 0.44 / 0.48 ms |
| QR p50 / p95 / p99 | 0.63 / 1.01 / 1.15 ms | 0.80 / 1.23 / 1.84 ms |
| Anonymous calorie redirect p50 / p95 / p99 | 0.29 / 0.44 / 0.49 ms | 0.37 / 0.65 / 2.18 ms |

Each endpoint sample used 30 Django test client requests on Windows. The follow-up
used the explicit localhost host. Results include process noise and mixed latency.
No external latency, CPU, peak memory, file timing, or installation benchmark was
measured. Calorie totals now use one aggregate instead of four and join food records
for rendering. Quiz scoring has a regression test for one correct-option query.

The elevated Python 3.12 suite recorded 32 passing tests and 71% line coverage for
the broad --cov=. target, which includes tests and migrations. Baseline coverage
was unmeasured. Django checks and migration consistency passed. The GitHub Actions
configuration was edited locally and has not executed. Dependency lock upgrades,
scanner installation, real Word checks, and live external checks are pending.
The baseline offline scanner gate was incomplete.

Apply the contact and quiz migrations to a backed-up database when ready. The current quiz migration leaves historical attempt timestamps unknown.
The historical user seed now creates an unusable password on fresh installs.
For existing installations, rotate the previously shipped administrator credential
using Django's changepassword command and replace the exposed Django secret before
deployment. No repository database migration or reset was performed.

Contact management now requires staff access. Logout and deletion require POST.
Calorie deletion returns to the tracker. The plagiarism reference corpus is now
read only. Phase 2 made new extractions ephemeral. Do not expose MEDIA_ROOT
as a public directory in production.

Set DJANGO_DEBUG=False, DJANGO_SECRET_KEY, and DJANGO_ALLOWED_HOSTS for production.
See .env.example for HTTPS and upload settings. DOCX conversion requires Word on Windows or macOS. Run the local
checks with poetry run pytest, poetry run python manage.py check, and poetry run
python manage.py makemigrations --check --dry-run.

## Phase 2

Private extraction now returns the rendered result with no-store caching and does
not persist uploads. The former media document URLs return 404. Broad Django media
serving was removed. Screenshots are available as staff-only downloads. Existing
files and records remain in place. The quiz migration leaves legacy timestamps
unknown and new attempts use the current time.

Verified removals include the unused quiz middleware and forms, the obsolete
calorie confirmation template, and three unused QR forms. Repository source
references were checked before removal. Dependency counts remain unchanged. The
reduced Poetry manifest and Django 5.2 LTS resolution were attempted, but Poetry
could not connect to files.pythonhosted.org. Both dependency files were restored.
Clean installation, vulnerability audit, live Word conversion, and Linux
CI execution are unverified.

Run the benchmark with poetry run python -m scripts.benchmark. The Phase 2 reference
uses Windows Python 3.12, in-memory SQLite, three warmups, 30 measured requests per
workload, one separate query count and one tracemalloc sample per workload.

| Workload | p50 / p95 / p99 ms | Queries | CPU ms / 30 | Python peak KiB |
| --- | --- | ---: | ---: | ---: |
| Home | 0.63 / 1.77 / 1.88 | 1 | 15.6 | 37 |
| QR | 4.36 / 6.04 / 6.36 | 0 | 125.0 | 79 |
| Expenses, 50 rows | 7.20 / 11.49 / 12.35 | 3 | 218.8 | 610 |
| Calories | 4.84 / 5.84 / 6.94 | 5 | 140.6 | 94 |
| Quiz scoring, 20 questions | 0.30 / 0.61 / 0.63 | 1 | 15.6 | 11 |
| PDF extraction | 2.11 / 2.46 / 2.51 | 1 | 62.5 | 47 |
| JPEG to PDF | 1.37 / 1.87 / 1.90 | 0 | 31.2 | 44 |
| PDF to JPEG | 4.45 / 5.13 / 5.28 | 0 | 125.0 | 1488 |
| Plagiarism | 3.10 / 5.44 / 6.61 | 1 | 93.8 | 50 |

All nine workloads recorded zero errors. Setup measured 394.39 ms once. This
reference has no equivalent Phase 1 workload for comparison. Tracemalloc reports
Python allocations and excludes native process memory. Cold versus warm startup,
temporary disk and mocked external integration benchmarks remain open.

The [V1 Phase 1 audit](v1-phase1.md) supersedes these historical baseline
measurements for the current twelve-workspace application.
