# Studio file privacy and deployment

Process. Download. Delete.

| Operation | Before this change | Current lifecycle |
| --- | --- | --- |
| JPEG to PDF, PDF to JPEG, DOCX to PDF | Request uploads and a spooled attachment. DOCX conversion already used an isolated directory. | Disk-backed request uploads use a private job directory. DOCX intermediates close before response delivery. Output spools close with the response. |
| PDF merge, split, reorder, rotation, optimization and inspection | Private output, with either a per-result temporary directory or an output spool. | The same output formats use a managed job directory. Disk-backed PDFs open by filename with PyMuPDF. Inspection produces no downloadable file. |
| PDF text extraction | The HTML contained a base64 copy of the original as well as the extracted text. | Editable text and TXT export remain available. The original PDF has a private, session-scoped repeat download with a fixed deadline. |
| Document comparison and TXT similarity | Text was processed in request memory. Large TXT uploads could spool to the system temp directory. | The similarity upload uses the same private job storage. Comparison results are private and sent with `no-store`. Neither workflow creates a retained document. |
| Image compression, resize, crop, conversion, passport, signature, watermark, metadata and batch ZIP | Browser object URLs held previews and outputs. Most operations sent uploads to Django and batch ZIPs used a spool. Supported JPEG rotation could complete locally. | The same browser/server split applies. The browser displays filename, format and size and releases object URLs on Clear files or navigation. Server uploads, logo files and spools use the private job lifecycle. |

Small uploads can remain in Django's memory upload handler. Output spools roll
over to disk at 1 MiB. Generated PDFs and Word intermediates use isolated
directories. Streamed results remain leased until the response closes, including
on WSGI client disconnect. Invalid uploads and processing exceptions release the
job. The server leaves early if the configured upload or processing limits fail.
Browsers with JavaScript keep conversion results as Blob URLs and download only
when the user clicks Download. The document conversion form labels its submit
button as a download action when JavaScript is unavailable.

The repeat download uses an unpredictable identifier and requires the original
Django session and user identity. No file contents or client-supplied filenames
are stored in the session, database, static directories, public media, browser
localStorage, or IndexedDB. Session data holds an opaque owner token and recent
result IDs. The server names the repeat download `document.pdf`. Clear files
uses CSRF-protected POST and revokes that download. Logout revokes the session's
downloads. An expired session cannot access its results. The stored file's
deadline is capped by the session expiry age at creation and never refreshed by
visits or downloads. When session state is invalidated outside logout, files
are eligible for physical removal at their own fixed deadlines.

## Environment and operations

- `VERSATOOLBOX_TEMP_RETENTION_SECONDS` defaults to 1800 and accepts 1–1800
  seconds. This sets the lifetime of repeat downloads and the age at which an
  abandoned job is eligible for cleanup. An active stream or job retains its
  lease until closure.
- `VERSATOOLBOX_TEMP_ROOT` optionally selects a dedicated private directory.
  By default, it is a checkout-specific subdirectory of the OS temporary
  directory. Use an ephemeral local directory on Render with permissions
  limited to the app account, outside the static and media roots. Keep the
  same path for workers on the same instance. Don't map it through a web server.
- The service permits up to three concurrent disk workspaces and 32 retained
  originals per instance, with up to four recent results per session in normal
  use. The default 10 MiB upload cap therefore limits retained source payloads
  to 320 MiB. Existing per-request upload, PDF page, decoded image and output
  limits still apply. Codec working memory and temporary filesystem overhead
  depend on the file and operation.
- Workers make a bounded cleanup pass at WSGI/ASGI startup and on subsequent
  activity at most once per 30 seconds per process. Cleanup uses OS locks to
  skip active work. The command can inspect or clean the full managed directory
  and shares the same locks. It only removes expired or revoked managed entries.

```sh
poetry run python manage.py cleanup_temp_files --dry-run
poetry run python manage.py cleanup_temp_files
```

An expired download becomes inaccessible immediately. Physical deletion can
only run when the process or command is running. Render can discard its
ephemeral filesystem at any time, including on restart, so users should
download results promptly. Deleting temporary files does not guarantee
physical erasure. The Windows/macOS Word requirement for DOCX conversion
continues to apply.

## Historical files

Existing extraction records and files, if present in a deployment, are outside
the cleanup root. Its legacy public document route still returns 404. The
local media inventory contained a default avatar and a report attachment,
totaling 20,891 bytes. The staff-only attachment is part of a separate feature.
No historical media is designated for deletion by this change.

## Local verification

Edge automation exercised 390 px and 1440 px in light and dark themes.
It checked browser-only JPEG rotation with zero POSTs, explicit PDF downloads,
Clear files, a batch ZIP with individual image links, repeat downloads and
expiration. A concurrent PDF conversion and batch image conversion each used
the same synthetic 2600 × 2000 JPEG of 4,557,262 bytes. Both succeeded, returning
4,559,104-byte PDF and 3,437,149-byte ZIP responses.

| Scratch payload checkpoint | Files | Bytes |
| --- | ---: | ---: |
| Before processing | 0 | 0 |
| Highest sample during concurrent conversions | 2 | 9,116,366 |
| After both streams closed | 0 | 0 |
| While the original PDF could be downloaded again | 1 | 849 |
| After expiry access returned HTTP 410 | 0 | 0 |

Disk samples exclude lock and metadata files and may miss short-lived peaks.
The Windows Django server used 96.6 MiB before the browser workload and peaked
at 229.3 MiB working set over the run. This is a local observation with synthetic
inputs and a threaded WSGI server. It does not establish a Render memory ceiling
for maximum-size inputs, multiple workers or native codecs. Production hosting,
Linux locks and actual Word conversion were outside this local verification.
