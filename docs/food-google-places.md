# Food Explorer Google Places prototype

Google Places is off by default and disabled in production settings. Google
documents a 100-request daily Demo Key allowance per supported API. Places
API (New) supports prototyping. This adapter implements Nearby Search, Text
Search, and Place Details. Availability with the pending key remains
unverified. The Demo Project terms prohibit production use. There is no
alternate credential or billing activation. [Demo Key documentation](https://developers.google.com/maps/demo-key)
· [Demo Project terms](https://cloud.google.com/terms/maps-platform/demo-project-terms)

## Local configuration after explicit approval

Use a dedicated personal Maps Demo Key with the variables in
`.env.example`. Keep `GOOGLE_PLACES_ENABLED=False` until a live smoke
test is authorized. These commands create a separate local SQLite database.

```powershell
$env:DJANGO_SETTINGS_MODULE = 'utility.demo_settings'
$env:DJANGO_DEBUG = 'True'
$env:VERSATOOLBOX_SQLITE_PATH = Join-Path (Get-Location) 'food-places-local.sqlite3'
$env:GOOGLE_PLACES_DAILY_LIMIT = '80'
$env:GOOGLE_PLACES_API_KEY = Read-Host 'Approved personal Maps Demo Key' -MaskInput
$env:GOOGLE_PLACES_ENABLED = 'True'
poetry run python manage.py migrate --noinput
poetry run python manage.py import_food_osm --apply
poetry run python manage.py runserver 127.0.0.1:8000
```

Django reads process environment variables. Keep the Places key separate
from Google sign-in credentials and out of source control, browser JavaScript,
URLs and logs. Confirm the approved account terms and applicable user
disclosures before live activation.

## Data handling

- On a fresh visit, a location or restaurant search must be confirmed before
  the first Google request. Nearby search uses a confirmed location. Browser location is optional and coarse
  coordinates are held in an HTTP-only session cookie. Google receives the
  rounded center and necessary search inputs only when discovery is enabled.
- Google results have a separate attributed section. The adapter holds
  display details only for the request. The database stores the Google Place
  ID, internal identity and VersaToolbox's own ratings, moderation and saves.
  No provider names, addresses, coordinates, photos, reviews or ratings are
  written to the database. Signed selections carry only the Place ID and
  expire after 30 minutes.
- Community QHV remains Quality 40%, Hygiene 40%, Value 20%. The cards show
  whole numbers and the detail keeps precision. Google cards omit distance
  because the prototype does not request provider coordinates.
- Trip Planner saves a generic dining stop with a Maps link keyed by Place ID.
  A stop without its own route location is excluded from multi-stop routing
  and still has individual directions. Confirmed Money Manager records store
  the user's amount and a generic description. Existing local-catalogue
  exports retain their existing details. [Places policy](https://developers.google.com/maps/documentation/places/web-service/policies)
  · [Place ID guidance](https://developers.google.com/maps/documentation/places/web-service/place-id)

## Quota and verification

The default cap is 80 sends total per UTC day across Nearby, Text and Details
combined, with a limit of 12 per signed-in user or anonymous session.
The database persists reservations and short-lived leases. A matching active
search is declined without spending another reservation. Failed provider sends
count, and the adapter does not retry automatically. External requests made
with the same credential are outside this application's guard. The cap is not
a billing guarantee. If Google is unavailable, the local catalogue, saved
references and external Google Maps link remain available.

The page keeps displayed provider content in the active document without
writing it to localStorage, sessions, database tables or a response cache.
Changing QHV preferences and budget filters sorts or filters that document.
The rating dialog, QHV update and Save only use VersaToolbox endpoints.
Only discovery or a separate request for a place's details needs Google's
service. Saving and rating an already displayed result do not fetch details.

## Offline location catalogue

`food_explorer/data/geonames-places.tsv.gz` is derived from GeoNames'
2026-12-29 `IN.zip`, `cities15000.zip`, `admin1CodesASCII.txt` and
`countryInfo.txt`, licensed under CC BY 4.0. The extract contains 40,297
populated places, including 9,786 in India. It keeps towns with known
populations of at least 1,000, administrative seats and populated localities
from India, plus the international cities extract. It excludes historical
and abandoned settlements, rounds independent coordinates to four decimal
places, and stores names, alternate ASCII spellings, state, country,
population and GeoNames ID. Labels distinguish places across states and
countries. Coverage and naming vary by region. [GeoNames distribution](https://download.geonames.org/export/dump/)
· [GeoNames licensing and credit](https://www.geonames.org/export/)

Location suggestions query the local extract. Recent entries store only
the confirmed location label and optional GeoNames ID in the browser.
An unmatched name can be submitted explicitly for Places Text Search
without a default-city bias. The app does not request or store Google
coordinates. Independently sourced OpenStreetMap listings and the existing
community submission flow retain separate provenance. No regional imports
were added in this revision.

Migration `food_explorer.0003_google_places` adds quota and lease tables,
widens external IDs and permits ID-only Google identities without stored
coordinates. No packages were added. Verification used isolated SQLite and
mocked responses. Edge captured discovery and rating at 390 and 1440 px in
light and dark themes. During the authorized Windows verification, system TLS
trust succeeded and Nearby, Text Search, and Details returned HTTP 200. This
does not establish provider-side usage or credential billing status.
The HTTPS client uses OS trust with certificate and hostname verification and
rejects redirects. Poetry's certificate override applies to its repository
traffic. Windows did not require a separate CA bundle for the Places client.
