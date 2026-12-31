# VersaToolbox modernization plan

## Discovery and baseline

This plan was written after reviewing the tracked source, Django routes, models and
migrations, templates and static references, dependency manifests, tests, CI workflow,
and repository hygiene. The current architecture is a Django modular monolith with
feature apps at the repository root. Keeping those app labels and route prefixes is
the lowest-risk approach; a wholesale directory migration is not justified by this
baseline.

| Area | Existing responsibility |
| --- | --- |
| `users` | Custom authentication, profiles, feedback, error reports, and staff user management |
| `api`, `fetch_data` | Contact message submission/API and staff message display/update |
| `qr_maker` | QR generation, Panchangam and cricket feed |
| `convertor`, `extract` | Image/document conversion, and PDF text extraction |
| `plagiarism` | TF-IDF similarity and marks calculation |
| `expense_tracker`, `calories_tracker` | User-owned expense and food-consumption records |
| `quiz` | Quiz authoring, taking, scoring, leaderboards, and retry restrictions |
| `mealrecipes` | Recipe API and saved recipes |
| `utility` | Shared settings, top-level URL registration, WSGI, and ASGI |

### Measured baseline

- Environment: Windows, Poetry 2.5.3, Poetry virtualenv Python 3.12.10, Django 5.0.
- `poetry check --lock`: completed with Poetry metadata deprecation warnings.
- `python manage.py check`: one warning for a missing `rest_framework/static` path.
- `python manage.py check --deploy`: seven deployment warnings, including debug mode,
  weak/insecure secret configuration, missing secure cookie/HTTPS settings, and the
  missing static path.
- `makemigrations --check --dry-run`: no model changes detected before modernization.
- `pytest -q`: 6 passed in 3.49 s; two deprecation warnings. Most app `tests.py` files
  are empty placeholders. The PyMuPDF test writes a PDF into the repository root;
  that generated file was removed after the baseline run.
- Warm in-process Django setup: 577.46 ms in one local run. Django test-client GETs
  (30 samples each) were: `/` 0.20/0.44/0.56 ms p50/p95/p99; `/qr/`
  0.63/1.01/1.15 ms; `/calories/` 0.29/0.44/0.49 ms (redirect to login). These are
  in-process measurements, not network or production latency.
- CPU, peak memory, database timings with representative records, file-processing
  duration, and external-service latency were not measured: the repository has no
  benchmark harness or representative workload, and external services were not called.
- Local Code Guardian baseline: native heuristics completed with 5 candidates. Its
  gate is INCOMPLETE because approved offline policy disables cloud checks and the
  Semgrep, Gitleaks, OSV-Scanner, Trivy, Reviewdog, ast-grep, and Checkov executables
  are absent. No source or results were transferred.

## Confirmed findings and priority

### P0 — security and data correctness

1. `utility/settings.py` has a committed Django secret, `DEBUG=True`, wildcard hosts,
   a stale static directory, and no production-only transport/cookie defaults.
2. `users/migrations/0002_add_users.py` creates a superuser with a fixed password.
   Treat the credential as exposed; do not print or reuse it. Preserve the applied
   migration sequence and provide a forward remediation/reset path.
3. `api.ContactMessageViewSet` exposes unrestricted CRUD. Message listing and
   `fetch_data` management views are not staff-protected. The mark-read view writes a
   non-model attribute, so its state is not persisted.
4. Expense deletion and calorie deletion do not scope objects to the current user.
   Calorie deletion is reachable by GET from the template. Quiz deletion also uses GET.
5. The custom email authentication backend does not check inactive users. Password
   changes lack Django form validation; staff password reset uses a shared fixed value.
6. File uploads are not bounded or content-validated. Converter output is persisted
   under static files, extraction removes shared files on the home page, and errors
   can expose internal exception text. Plagiarism uploads use user filenames and
   low-similarity submissions mutate a shared corpus.
7. External integrations did not consistently set request timeouts.
   before being returned as a streaming response.

### P1 — performance and maintainability

1. Calorie totals issue four aggregate queries and omit consumed quantity. Its
   consumed-food template can also trigger per-row food lookups.
2. Quiz scoring queries correct options once per question. Retry state depends on the
   browser session, and quiz authoring can leave partial records after malformed input.
3. Heavy machine-learning and PDF modules are imported during URL
   loading. The plagiarism utility prints a path on startup.
4. Duplicate imports, no-op authentication signals, unused
   form/model candidates, and unreferenced conversion output assets need verification
   before removal.

### P2 — delivery and repository hygiene

1. Django 5.0 is out of support. Poetry currently lists many transitive packages as
   direct dependencies; `requirements.txt` duplicates Poetry. Preserve the Windows
   DOCX conversion limitation in docs.
2. CI provisions PostgreSQL while settings use SQLite, and coverage targets a package
   that does not exist. CI only targets one named branch.
3. Python bytecode from multiple Python versions and a Jupyter checkpoint are tracked.
   SQLite and media data are also tracked; database and user-upload data must remain
   untouched in this modernization.
4. The repository has no `.env.example`, architecture guide, reproducible Windows and
   Linux setup notes, or concise operator/developer guidance.

## Implementation order and checklist

- [x] Inventory apps, routes, models, migrations, templates, dependencies, tests, CI,
  generated artifacts, and external integrations.
- [x] Record existing checks and local latency baseline.
- [x] Write prioritized plan before implementation.
- [ ] Centralize environment-backed settings and remove unsafe production defaults.
- [ ] Repair authentication, staff permissions, ownership, and state-changing methods.
- [ ] Correct calorie aggregation and quiz query/scoring behavior; add regression tests.
- [ ] Bound and isolate uploaded-file processing; remove shared destructive cleanup and
  unsafe exception output.
- [ ] Add external request timeouts and remove response buffering where a bounded
  streaming implementation is practical.
- [ ] Split unrelated QR responsibilities into small feature modules while retaining
  existing URL paths and app labels.
- [ ] Remove only verified dead code and generated artifacts; retain user data and the
  existing database file.
- [ ] Simplify direct dependency declarations and update the lock through Poetry when
  compatible package metadata is available; record any blocked upgrade honestly.
- [ ] Align CI, repository ignore rules, README, and architecture documentation.
- [ ] Run regression tests and checks; repeat the same in-process timing workload and
  report scanner/benchmark limits.

## Migration and data policy

Existing app labels, URL paths, tables, and migration dependencies are to remain
stable. Additive changes may be used only where needed to make existing behavior
work (for example, persisting contact read state). Do not run a migration against
the tracked `db.sqlite3` during this task. The seeded administrator credential is
considered exposed; production operators must establish a new administrator password
before relying on a deployment. Any pending migration that changes that account's
credential must be reviewed before it is applied to a database.

## Phase 2 checklist

- [x] Protect extraction uploads and staff screenshot delivery.
- [x] Preserve unknown timestamps on legacy quiz attempts.
- [x] Remove verified obsolete forms, middleware, and confirmation template.
- [x] Run isolated SQLite migrations in the representative benchmark and test suite.
- [x] Establish a reference for nine workloads and application coverage.
- [ ] Complete Poetry upgrade and clean install. Package host connection failed.
- [ ] Execute CI on Windows and Linux and complete scanner coverage.
- [ ] Expand benchmark and regression coverage for external services and Word.
