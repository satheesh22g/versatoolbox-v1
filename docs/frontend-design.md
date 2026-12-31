# VersaToolbox frontend

The interface uses the shared HTML shell in templates/versa_base.html and local
CSS and JavaScript in static/css/versa.css and static/js/versa.js. Extend the
shell for tool, account, and staff pages. The shell owns document metadata,
keyboard skip navigation, the header, theme control, notification region, and
footer. The dot V is inline for theme inheritance and an SVG file for the favicon.

## Components

- The toolbox catalog lives in qr_maker/templates/index.html. Both launcher
  routes use this source. Add an anchor with a category, a description, and a
  24 px outline icon. Keep route authorization in Django.
- Select colors through the shared tokens. New visitors use their system
  preference. Local storage records light, dark, or system selection.
- Use tool-panel for focused workflows, summary for existing totals, and
  table-scroll for wide tables. Preserve native form labels, CSRF tokens,
  submission methods, and field names.
- Use file-upload.html inside an existing multipart POST form. Pass the
  feature-specific field name, formats, and multiple-file configuration.
  Upload limits come from Django settings. The server remains authoritative
  for content validation. The status text indicates submission and file
  selection without estimating progress.
- Use explicit controls and live status for copy, errors, and deletion.
  Keep focus outlines and respect reduced-motion preferences.

## Verification scope

The toolbox was checked in headless Edge at 360, 390, 768, 1024, 1440, and 1920 px.
Search, category filters, clear, Ctrl+K, appearance preference storage, and
toolbox JavaScript exceptions were checked. Desktop, mobile, and upload
screenshots were captured. Shared CSS, JavaScript, and favicon total roughly
13 KB raw. No equivalent pre-change rendering benchmark was recorded.

The dashboard, login, upload tools, QR, Panchangam, cricket, and expense
list use the local design system directly. Other templates share the shell but
some retain existing Bootstrap, jQuery, Chart.js, or page styles. Staff and
complex result pages still need a dedicated visual and keyboard pass before a
site-wide accessibility claim. Existing Word and external service
requirements still apply.

## Staff, quiz, and result pass

Staff account management, reports, contact messages, profile, feedback, and
password forms use local panels and native disclosure controls. Contact read
status uses an explicit CSRF protected POST and restores focus to the message.
Quiz authoring focuses newly added questions. Quiz taking uses fieldsets and
native radio groups. The leaderboard and cooldown screens use the shared shell.
Recipe and document comparison results use the local components.

Removed the unreferenced legacy navigation, base and footer templates, login
stylesheet and image, and the extraction error stylesheet. The two generic
error templates now share templates/error.html. No package manifest changed.
Some unrelated pages still reference Bootstrap or Chart.js, and Django admin
keeps its own assets.

Django system checks passed and 66 tests passed. Edge rendered eight populated
staff and quiz pages and four populated result fixtures at 360, 390, 768, 1024,
1440, and 1920 px with no horizontal page overflow. The keyboard pass checked
skip navigation, opening the contact disclosure, POSTing the read status,
restoring focus, adding a quiz question, and selecting a quiz answer by arrow
key. The tested pages reported no JavaScript exceptions. This was a targeted
check and did not include screen reader testing or a full WCAG audit.

Browser verification used synthetic data on in-memory SQLite. The tracked
database already shows a working tree modification, which was left in place.
