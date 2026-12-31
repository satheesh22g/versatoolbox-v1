# Architecture

VersaToolbox is a Django modular monolith with SQLite, Django templates, and a
DRF contact endpoint. The root application directories retain their existing
labels and migration dependencies. The URL configuration delegates to each app.

- Users handles authentication, profiles, and staff report delivery. Contact
  persists in api and is presented in fetch_data.
- QR, Panchangam, and cricket have separate handlers within qr_maker.
  Recipe routes remain in mealrecipes. Document comparison handlers live in plagiarism.
- Convertor streams bounded outputs. Extract returns selectable text and a
  session-owned temporary download of the original PDF. Studio scratch storage
  is separate from media and static files, and no new extraction records are
  created. Legacy records and files are retained, and their old public URLs
  return 404. See [Studio file privacy](studio-file-privacy.md).
- Reports retain their screenshot in file storage and expose a staff-only download
  by report ID. Deployment must avoid a public alias for the media directory.
- Expense and calorie records belong to the authenticated user. Quiz owns scoring
  and records attempt timestamps for cooldowns. Attempts without a historical
  timestamp do not start a new cooldown.

Use Django forms for validation where there is a form lifecycle. Keep integration
timeouts and response validation near the integration. Extract services when
several HTTP handlers share operations or when domain behavior warrants direct tests.

## Recovery shell and schema compatibility

The shared shell uses the tool registry for desktop and mobile navigation,
breadcrumbs and direct search. Document comparison is part of Document Studio
discovery. A scoped schema recovery middleware handles known missing SQLite
workspace columns and tables. Deployment remains responsible for taking a
backup and applying migrations. See [product recovery](product-recovery.md).

The V1 Phase 1 audit records the Django 5.2 LTS configuration, measured
performance, storage and deployment verification. See [V1 Phase 1](v1-phase1.md).
