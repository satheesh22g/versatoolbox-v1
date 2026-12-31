# Trip Planner

Open /trips/ after signing in. Create a trip with local travel dates, a time
zone and comma-separated traveler nicknames. The trip overview links to the
itinerary, bookings, budget, packing and places/notes workspaces.

## Isolated demo on Windows

```powershell
$env:DJANGO_SETTINGS_MODULE = "utility.demo_settings"
$env:VERSATOOLBOX_SQLITE_PATH = Join-Path $env:TEMP 'versatoolbox-trips-demo.sqlite3'
poetry run python manage.py migrate
poetry run python manage.py seed_trips_demo --demo-user --dry-run
poetry run python manage.py seed_trips_demo --demo-user
poetry run python manage.py changepassword trip-demo
poetry run python manage.py runserver 127.0.0.1:8002
```

Sign in at http://127.0.0.1:8002/login/ as trip-demo and open
http://127.0.0.1:8002/trips/. Use --user with an existing account in the
isolated database. To refresh only that user's synthetic trips, use
--replace-demo --confirm. The command refuses the tracked SQLite file and
non-SQLite databases. Every trip, price and booking in the demo is synthetic.

## How it works

- No remote maps libraries, travel scraping, AI, or booking APIs are used.
  Maps requests occur only when users open links. The app follows the
  [Google Maps URL documentation](https://developers.google.com/maps/documentation/urls/get-started).
  Route links keep itinerary order, cap mobile segments at three intermediate
  stops, split transit into individual legs and enforce the 2,048-character
  limit. An oversized single leg produces an error asking for shorter
  addresses. Route optimization and live nearby results are outside the app.
- The trip time zone drives countdowns, booking displays, and reminder dates.
  Opening VersaToolbox checks eligibility and creates one notification per
  event occurrence. A dated note supports a custom task. External notifications
  and automatic calendar sync are absent.
- Calendar links omit private notes and references. An ICS download may
  explicitly include notes with ?notes=1. A timed entry without an end uses
  one hour. An activity without a start time is an all-day event. Timed
  events use UTC instants with source zone retained for Google Calendar.
  Print options independently include private details or financial totals.
- Confirmed booking commitments, estimates and actual expenses stay distinct.
  Link an expense to its booking to count the unpaid portion only. Budgets
  and daily metrics use the trip currency. Other currencies are listed
  independently. Shared splits allocate cents by largest remainder, with a
  stable tie order, and settlement suggestions do not initiate payments.
- Recording an actual expense in Money Manager is explicit and idempotent.
  Reverse the link before editing a linked trip expense. An independently
  edited Money Manager record blocks reversal. Deleting a trip retains Money
  Manager financial transactions. Duplication copies planning records
  (activities, places, packing, notes and category budgets), without copying
  bookings, confirmed expenses, or reminder settings.
- A built-in illustration avoids remote image loading. User-uploaded covers,
  shared editing, and live provider integration are outside this implementation.

## Migration and source

Apply the additive trips migration with manage.py migrate against an approved
database. Django models and constraints are portable. Local verification uses
SQLite. PostgreSQL and Render were not exercised. No dependency was added.

The trips package contains models, forms, workflows, templates, migration,
regression tests and demo command. The shared tool registry, header, reminder
service, and shell expose the workspace and its notifications. Page-specific
styles are in static/css/trips.css.
