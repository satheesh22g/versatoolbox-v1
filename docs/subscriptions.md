# Subscription Tracker

Open /subscriptions/ after signing in. The workspace includes Overview,
Subscriptions, Calendar, History, and Alerts. Use separate currency filters for
forecasting and confirmed spending. Currency values are never converted or added
across currencies. The seven-day and timeline totals include renewals through
the last displayed day. Overdue items stay visible in the renewal list.

## Isolated local demo

From PowerShell in the repository:

```powershell
$env:DJANGO_SETTINGS_MODULE = "utility.demo_settings"
$env:VERSATOOLBOX_SQLITE_PATH = Join-Path $env:TEMP 'versatoolbox-subscriptions-demo.sqlite3'
poetry run python manage.py migrate
poetry run python manage.py seed_subscriptions_demo --demo-user --dry-run
poetry run python manage.py seed_subscriptions_demo --demo-user
poetry run python manage.py changepassword subscription-demo
poetry run python manage.py runserver 127.0.0.1:8001
```

Sign in at http://127.0.0.1:8001/login/ with the password set above and open
http://127.0.0.1:8001/subscriptions/. Use `--user existing-name` to seed an
existing user in that isolated database. To refresh synthetic dates, rerun with
`--replace-demo --confirm`. Replacement is limited to the owner's identified
demo records. All demo prices are synthetic.

## Billing, time zones, and privacy

- Calendar cycles use the intended day of the month and clamp shorter months.
  Paying a renewal advances its expected date, even when payment comes late.
  Weekly recurring cost uses 52 payments per year. Custom daily intervals
  use 365 days per year. Monthly and annual figures are projections.
- The header reads the browser's IANA time-zone setting and stores it in the
  authenticated session. The server falls back to the configured application
  zone until the browser reports a valid value. No geolocation permission,
  GPS, or IP-derived location is used.
- Reminders are evaluated on authenticated visits and deduplicated per renewal.
  A changed date or a new billing cycle gets its own occurrence. Paused and
  cancelled subscriptions are excluded. Reading and dismissing only affect
  that occurrence. No reminders are delivered while the app is closed.
- Money Manager receives an expense only after the user checks the option and
  confirms payment. Reversal is limited to the latest confirmation with an
  unchanged next renewal. Its unmodified linked expense is removed. An edited
  linked expense blocks reversal so its changes are not lost.
- Additive migrations are under subscriptions/migrations. The demo seeder
  refuses the tracked db.sqlite3 and non-SQLite configurations. Models use
  portable Django constraints. PostgreSQL and Render were not run against a
  live deployment. No new packages, workers, or external notification
  services are required.

## Main files

- subscriptions/models.py, services.py, dates.py, reminders.py, forms.py,
  views.py, urls.py, and migrations.
- subscriptions/templates/subscriptions/ and static/css/subscriptions.css.
- subscriptions/management/commands/seed_subscriptions_demo.py and
  subscriptions/tests.py.
- The shared header, context processor, workspace registry, shell assets and
  settings register notifications, time-zone detection, and local database
  selection.
