# Google sign-in

Google-only sign-in is the default. Password login, password management, and
disconnecting the Google identity are disabled in this mode. The legacy
password migration and linking steps below require an operator to explicitly
set `GOOGLE_ONLY_SIGN_IN=False` during an authorized migration window. Use
a fresh SQLite database for new Google-only instances.

Google is off unless `GOOGLE_OAUTH_ENABLED` is true and both credential
variables are present. Django reads process environment variables.
`.env.example` is a reference and Django does not automatically load a
`.env` file.

## Authorized local verification

1. In the VersaToolbox Google Cloud project's **Web application** OAuth client,
   confirm the authorized JavaScript origin is `http://127.0.0.1:8000` and
   the authorized redirect URI is
   `http://127.0.0.1:8000/accounts/google/login/callback/`. If the consent
   screen is in Testing mode, add only the personal test account explicitly
   authorized for this check. The app requests `openid email profile`.
2. Stop any previous local development instance on port 8000. From the repo
   in PowerShell 7, run the commands below. They create a fresh isolated
   SQLite file. Do not share a shell transcript or credential values.

   ```powershell
   $env:DJANGO_SETTINGS_MODULE = "utility.demo_settings"
   $env:DJANGO_DEBUG = "True"
   $env:DJANGO_ALLOWED_HOSTS = "127.0.0.1"
   $env:VERSATOOLBOX_SQLITE_PATH = Join-Path (Get-Location) "google-local-test.sqlite3"
   $env:GOOGLE_OAUTH_ENABLED = "True"
   $env:GOOGLE_CLIENT_ID = Read-Host "Google OAuth Client ID"
   $env:GOOGLE_CLIENT_SECRET = Read-Host "Google OAuth Client Secret" -MaskInput
   poetry sync
   poetry run python manage.py migrate --noinput
   poetry run python manage.py runserver 127.0.0.1:8000
   ```

3. Visit `http://127.0.0.1:8000/register/` and use **Continue with Google**
   with an authorized account whose email is new to the isolated database.
   Confirm the dashboard loads, sign out, and confirm the same user returns
   when signing in with Google. Set a password from the profile within five
   minutes of signing in. Confirm both sign-in methods work.
4. For the collision test, use a separate isolated database or a different
   authorized Google test identity. Create a local account with the same email
   and add a test expense. Assert that Google sign-in first directs you to
   authenticate with the existing password. Sign in with that password, open
   **Profile → Connected accounts**, re-enter the password, then connect the
   matching Google account. Confirm the same expense remains after signing out
   and returning via Google.
5. To end the session, stop the development server and remove the environment
   variables `GOOGLE_CLIENT_SECRET`, `GOOGLE_CLIENT_ID` and
   `GOOGLE_OAUTH_ENABLED` from that shell.

For a future approved Render rollout, add the exact HTTPS service origin
and `https://<approved-host>/accounts/google/login/callback/` to the OAuth
client. Supply credentials only through the Render environment and add the
host and origin to Django's approved host and CSRF settings. Run migrations
through the approved database procedure before enabling Google. Keep proxy
access logs query-free for the callback.

## Identity and security

- django-allauth 65.23.4 supplies the OAuth code flow and additive account
  and social-account migrations. The existing custom user table remains the
  sole source of application users. The allauth social-account table enforces
  uniqueness for the Google provider and stable subject.
- The app requires a signed Google ID token, validates issuer, audience and
  expiry using the provider verifier, and checks a per-flow nonce and a
  verified email. Allauth handles provider-bound state and S256 PKCE. OAuth
  begins with a CSRF-protected POST and uses fixed local redirect destinations.
  The mapping stores the subject and displayed Google email. Access tokens
  and refresh tokens are not stored.
- A matching email never signs an existing user in by itself. Linking requires
  that user's current password and the same verified Google email. The
  callback is bound to the local account and a five-minute proof window.
  Disconnecting also requires the current password and an existing usable
  alternative. A Google-only user can set a Django password after a fresh
  Google login. Existing Django password login and staff-managed password
  reset remain available. The prior app had no public password reset page.
- Google signups normalize email and save the user and social association in
  one transaction. The database enforces unique email, username and social
  subject. A losing concurrent callback rolls back and can be retried. Linking
  preserves the original user and its permissions, password and workspace
  ownership. Inactive users are rejected and Google signups receive no
  staff privileges.

Provider exchanges in the regression suite are mocked. Live consent,
Google Cloud credential acceptance, and the production callback have yet
to be exercised.

## Local verification

The isolated regression suite passed 182 tests. The OAuth cases cover
registration, repeat sign-in by subject, matching-email refusal, linking,
record and permission preservation, password setup, disconnection, inactive
users, invalid state and nonce, cancellation, unverified addresses, a simulated
duplicate-subject race, CSRF, and fixed local redirects. The eight Edge
captures verify login and registration at 390 px and 1440 px in both themes.

The Poetry lock added django-allauth and its supporting packages
`cryptography`, `oauthlib`, `PyJWT`, `cffi` and `pycparser`. The audit
checked 59 pinned packages and reported the previously recorded Pillow
CVE-2026-137940. It reported no vulnerabilities in the added packages at the
time of the check.
