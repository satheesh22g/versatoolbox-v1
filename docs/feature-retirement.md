# Feature retirement verification

The catalog now has eight workspaces in three categories. Data Generator,
Quote Generator, Phone Lookup, YouTube Downloader, image and scanned-PDF OCR,
and Western Zodiac routes return 404. The standalone Text Analyzer also
returns 404. Document Studio now lists passage comparison, corpus similarity,
and selectable PDF text extraction.

## Removed code and dependencies

- Removed the TextForge source package, including routes, views, and templates.
  It had no applied migration files or database models.
- Removed quote views, URLs, forms, templates, and empty admin/test modules.
  Kept the quotegenerator app label, Quote model, and both historical migrations.
  The obsolete quotegenerator_quote table and its records remain intact.
- Removed the phone lookup, Western Zodiac, and video downloader modules,
  templates, and their exclusive forms and tests from qr_maker. Kept QR,
  Panchangam, cricket, and their shared routing.
- Removed the remaining image extraction route and redirect. Kept extract's
  historical models, migrations, and records, plus the PDF extraction service.
- Replaced the standalone text analyzer view and template with passage
  comparison under /convertor/compare-text/. Kept the document corpus and
  similarity scoring workflow.
- The Poetry lock decreased from 69 to 67 packages in this cleanup, after
  removing Faker and pytube. The preceding OCR cleanup had already removed
  pytesseract. phonenumbers remains a direct requirement for telephone QR
  validation and E.164 formatting. No unrelated dependency version changed.

## Local verification

- 112 regression tests passed. Django system checks and migration consistency
  checks passed. Poetry reported a consistent lock with pre-existing metadata
  deprecation warnings.
- A synthetic in-memory database migrated from empty for the browser review.
  A separate SQLite backup opened from the existing database in read-only mode
  had no migrations pending and preserved both user and quote record counts.
  The tracked database's SHA-256 matched its pre-cleanup checksum.
- Edge opened all eight workspaces at 390 and 1440 pixels. It checked the
  homepage, sidebar/drawer, global search, profile, and passage comparison.
  The browser fixture used a synthetic cricket board, so it did not verify
  the external live feed.
- Remaining legacy route strings are intentional regression assertions.
  Historical quote references are required by migration compatibility.
