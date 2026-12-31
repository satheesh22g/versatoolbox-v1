# Dependencies

Poetry is authoritative. Use pyproject.toml and poetry.lock together and run
poetry sync. CI uses the lock directly. PDF decoding uses PyMuPDF, image
processing uses Pillow, and img2pdf wraps original JPEGs into a PDF. The lock
retains runtime requirements of these and the other active features.
docx2pdf is installed only on Windows and macOS. Windows and Linux use
Python 3.11 or 3.12. PostgreSQL uses Psycopg when explicitly configured.
