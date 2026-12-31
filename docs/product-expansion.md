# Product expansion

## Local progress

| Phase | Implemented and exercised | Still open |
| --- | --- | --- |
| Organization | One registry drives home and dashboard workspaces and search. The current catalog lists supported workspaces. | Full navigation and breadcrumb registry integration. |
| Documents | Conversion hub and merge, split, extract, reorder, rotate, lossless optimization, and metadata inspection. Existing conversions and ephemeral upload handling retained. | Richer previews and LibreOffice conversion fidelity validation. The merge intake now provides keyboard file ordering. |
| Money Manager | Income and expenses, private edits, currency isolated totals, filters, pagination, category spending, monthly budgets, savings goals, monthly recurring dates, currency-specific annual comparisons, daily and monthly meters, and bounded CSV import/export. | Separate account records, automatic recurrence posting, account balance trends, and anomaly insights. |
| Nutrition Tracker | Food search, custom foods, food-specific mass conversion, preview, meal grouping, editing, and immutable snapshots for new logs. User-defined targets, optional water logging, and dry-run validation of curated USDA reference data. Unknown nutrients remain unknown. | An imported regional catalog, weekly and monthly analytics, and reusable meal templates. |
| Recipe Studio | Existing ingredient discovery, private custom recipes, search and vegetarian filtering, portion scaling, shopping list, known/partial nutrition and tracker logging. | Broader discovery and verified portion/cuisine catalog. |

## Source and dependency decisions

- LibreOffice offers headless DOCX conversion. It needs a local binary, isolated profiles and representative formatting tests before replacing the current Word path. [LibreOffice startup parameters](https://help.libreoffice.org/latest/en-GB/text/shared/guide/start_parameters.html)
- USDA FoodData Central is CC0 and has downloadable releases and a keyed API. It is a usable source for a small attributed offline catalog. Indian Food Composition Tables are regionally relevant, but redistribution permission was not established here. Open Food Facts is useful for packaged foods and requires ODbL consideration and attribution. The offline FoodData Central importer supports curated JSON details; no reference data was imported into the workspace database. Legacy values are labeled unverified estimates. [USDA API guide](https://fdc.nal.usda.gov/api-guide/) · [ICMR-NIN IFCT](https://www.nin.res.in/ebooks/IFCT2017_16122024.pdf) · [Open Food Facts API terms](https://support.openfoodfacts.org/help/en-gb/12-api-data-reuse/94-are-there-conditions-to-use-the-api)
- Custom recipes are server stored and owner scoped. Existing TheMealDB discovery remains a remote lookup. Do not bulk copy or republish its data or images without appropriate rights; public deployment should review its production-key terms. [TheMealDB API docs](https://www.themealdb.com/documentation)
- Current Telugu calendar conventions and tests are documented in [Telugu Panchangam](panchangam.md).

## Migration and verification

Expense Tracker, Calories Tracker, and Recipe Studio have additive migrations. Legacy expense records retain their amounts, dates, descriptions and ownership and default to INR expenses. Legacy nutrition logs retain their existing data; new logs have stored snapshots. Migrate a reviewed backup before starting the application against an existing database. No Python package was added.


## Local changes and measurement

- Workspace organization: utility/tool_registry.py, users/context_processors.py, the shared
  templates and assets, and the dashboard catalog.
- QR Studio: qr_maker/qr_studio.py and static/js/qr-studio.js.
- Document operations: convertor/pdf_studio.py, convertor views and templates.
- Data models and services: expense_tracker, calories_tracker, and mealrecipes.
  New migrations are expense_tracker 0002–0003, calories_tracker 0005–0006, and
  mealrecipes 0001. Core deployment and package manifests were not changed.

Run the offline importer without database writes using
poetry run python manage.py import_usda_foods ./fdc-food-details.json. Input is a
JSON array of Foundation or SR Legacy full food records from FoodData Central.
Import only after review by adding --apply with the intended database configured.
The importer retains existing source records and preserves unknown nutrients.

Headless Edge checked nine workspace routes at 360, 390, 768 and 1440 px using
an in-memory database, and rendered a real 320 px QR preview with an SVG download action.

The existing in-memory benchmark recorded zero errors for nine workloads over 30
iterations. Reference p50 values were home 1.31 ms, QR preview 7.55 ms, Money
Manager 7.86 ms, Nutrition Tracker 6.64 ms, and PDF extraction 2.07 ms. The new
workflows differ from the old benchmarks. In particular, the seeded financial
rows use a historical month while this benchmark opened the current month, so
the finance figure describes the landing page and does not measure a populated
ledger. No overall speedup is claimed.

The next recovery pass added shared navigation and a five-food USDA data
migration. See [product recovery](product-recovery.md) for the actual pending
database upgrade, browser validation, and remaining blockers.
