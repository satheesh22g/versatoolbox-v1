# Food Explorer and QHV Index

Open /food/ for real listings and /food/?dataset=demo for fictional fixtures.
The default catalogue is local. An optional [Google Places prototype](food-google-places.md)
adds discovery in authorized local testing. The default catalogue requires no
paid API or additional service.

## Isolated local setup

```powershell
$env:DJANGO_SETTINGS_MODULE = "utility.demo_settings"
$env:VERSATOOLBOX_SQLITE_PATH = Join-Path $env:TEMP 'versatoolbox-food-explorer.sqlite3'
poetry run python manage.py migrate
poetry run python manage.py import_food_osm
poetry run python manage.py import_food_osm --apply
poetry run python manage.py seed_food_explorer_demo --dry-run
poetry run python manage.py seed_food_explorer_demo
poetry run python manage.py createsuperuser
poetry run python manage.py runserver 127.0.0.1:8003
```

The demo command rejects the tracked database and non-SQLite environments.
Only fictional source records are replaced by --replace-demo --confirm.
Synthetic reviews are attached to fictional identities and unusable accounts.
The OSM preview command does not write any data. Applying the import is explicit.
The stock database starts without restaurant listings until records are imported
or approved by staff. No ratings are imported with the OSM records.

## Source and coverage

The bundled snapshot is a bounded Anantapur rectangle (14.6419, 77.5506) to
(14.7219, 77.6506). A one-time Overpass query requested up to 200 named features
with amenity tags restaurant, cafe, fast_food or food_court. It returned
seven usable records, four cafés and three restaurants. No tagged fast-food or
food-court records met that specific query. Hotels with dining, tiffin centres,
messes, dhabas and street food are accepted through independently sourced
community submissions. This extract does not establish citywide coverage,
operating status, current prices, or venue hygiene.

The separate snapshot at food_explorer/data/anantapur-osm.json and derived
OSM records are © OpenStreetMap contributors under ODbL.
[Licence and attribution](https://www.openstreetmap.org/copyright) ·
[OpenStreetMap Foundation attribution guidance](https://osmfoundation.org/wiki/Licence/Attribution_Guidelines)

No commercial catalogue or reviews were scraped. Each OSM identity keeps its
element type and ID, attribution and short source link. Community and OSM
identities are stored with separate provenance. Staff can explicitly merge
same-source duplicates into an active identity, retaining the old identity and
its conflicting ratings as history. Names alone never cause automatic merges.
Pending submissions and closed listings do not appear in discovery.

## Scoring and operation

The in-app methodology documents QHV v1.0. The index uses independent community
ratings on the (mean − 1) × 25 scale and the fixed 40/40/20 weights. Ranking
applies 90-day decay and three neutral prior observations per dimension, then
uses the selected preference weights. This never rewrites QHV. Alternatives
honor the current filters and exclude candidates dominated on all known
comparison dimensions when both prices are available.

Distance uses Haversine and is straight-line only. The browser requests
geolocation only when the user presses the location button. Permission-based
coordinates are rounded to three decimals before submission. Search coordinates
are not saved to the database or preference cookie, although they can appear
in the legacy hand-authored URLs that explicitly include coordinates. The current interface uses a POST and a coarse, HTTP-only browser session cookie, without coordinates in normal access URLs. Manual location is
available independently of browser permission. Visit/proximity badges are
not enabled.

Trip destinations outside the offline catalogue can be submitted as locality text
for local discovery. Google Maps links leave the app and do not import results.
A Money Manager entry requires explicit confirmation and a repeat submission
of the same receipt is idempotent. Restaurant ratings are not nutrition data.

## Source files and migration

The food_explorer package holds identity and rating models, moderation,
source adapter and management commands, scoring, templates and tests.
static/css/food-explorer.css and static/js/food-explorer.js provide page
styling and optional location controls. The tool registry, URL table, settings
and Trip Planner link register the workspace. Apply the additive migrations to
an approved database. Verification uses SQLite; PostgreSQL and Render have
not been exercised. No deployment changes are required for local use.

## Measured local results

On a temporary migrated SQLite copy, 25 Django client requests were made per
view with seven real listings and eight fictional listings. Warm medians
were 18.43 ms for real discovery and 26.34 ms for demo discovery. Each warm
request used one SQL query. First requests took 560.09 ms and 33.14 ms
respectively, with two queries each. The first request includes Django
startup/template work, and these figures are not production latency claims.

Edge rendered both themes at 390 and 1440 pixels. It exercised a real pilot
list, fictional QHV disclosures and alternatives, an empty state, and both
granted and denied browser geolocation. The degree of real restaurant
coverage was measured from the bounded OSM query, independently of the demo.
