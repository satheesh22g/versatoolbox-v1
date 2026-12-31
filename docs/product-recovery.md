# Product recovery

## Runtime diagnosis

A SQLite read-only backup of the tracked database reproduced the reported
failures. Django expected expense_tracker_expense.kind,
calories_tracker_consume.meal, and the mealrecipes_recipe table. Seven migrations
were unapplied at discovery. Applying them to the isolated copy restored all
three routes. A second copy run included the new USDA starter migration, checked
that legacy expense and food log counts were preserved, and confirmed that the
tracked database checksum was unchanged.

The shared recovery middleware returns a 503 setup page for known missing
workspace schema errors. Other operational errors still surface normally.
The application does not run migrations automatically.

## Local database status

After user approval, a verified SQLite backup was created at
`local-db-backups/db-before-migrate-20261224-141620-022447.sqlite3`.
All eight pending migrations were then applied to the configured local database.
Integrity and foreign key checks passed. All five existing food logs and
fifteen existing foods were preserved, five USDA foods were seeded, and the
finance, nutrition, and recipe pages returned HTTP 200 against the local
database. No later migration was applied as part of the UI follow-up.

## Interface and verification

The shared shell includes a collapsible desktop sidebar, a native mobile
navigation drawer, global keyboard search, separated breadcrumbs, account
actions, and a shared footer. The workspace registry provides sidebar,
homepage, palette, and breadcrumb labels. Document similarity and text
comparison are accessible from Document Studio. The Text Analyzer compatibility
route remains available. Cricket Scores is retained in homepage and sidebar
navigation, and the existing India score, commentary, tabs, and automatic
updates remain wired.

Edge rendered twelve representative workspace routes at 360, 390, 768, 1024,
1440, and 1920 px on a synthetic database. It checked Escape and focus return
on the mobile drawer, Ctrl+K search for Cricket Scores, persisted desktop
sidebar collapse, QR preview, transaction creation, and food preview and save.
It did not exercise every edit, deletion, import, export, theme, or screen
reader combination. No production data was used for browser validation.

Files include templates/versa_base.html, templates/workspace-sidebar.html,
templates/schema-recovery.html, static/css/shell.css, static/js/shell.js,
utility/tool_registry.py, utility/workspace_recovery.py, document and tracker
templates, calories_tracker migration 0007 and source JSON, and frontend
regression tests. No Python dependency was added.

## Reference data and blocked capabilities

The five USDA FoodData Central SR Legacy entries are cooked white rice, boiled
lentils, plain whole-milk yogurt, hard-boiled egg, and roasted chicken breast.
They use their source's 100 g reference values. Cup and piece conversions are
included only where a source portion was present. They are reference foods,
not nutrient values for prepared regional dishes. Idli, dosa, chapati, sambar
and other regional recipes still need suitable licensed reference values.
See the FDC IDs in calories_tracker/migrations/usda_starter.json.
[USDA FoodData Central API and CC0 data](https://fdc.nal.usda.gov/api-guide/)

For the current calendar calculation rules and verification, see
[Telugu Panchangam](panchangam.md).

## Sidebar follow-up

The homepage and dashboard use the full width with no sidebar. Desktop workspace
pages use an icon rail with the toggle at its bottom. Pointer hover and keyboard
focus on an icon expand it within a 168 px reserved column without covering or
moving the workspace. Mobile uses its separate navigation drawer. Cricket
remains discoverable and its homepage India score is retained.
