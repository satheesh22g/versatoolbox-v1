#!/usr/bin/env bash
set -euo pipefail

python scripts/check_release_files.py
poetry check --lock
poetry sync --only main --no-interaction
# Collect with the real production static backend, using inert build-only settings.
poetry run python manage.py collectstatic --noinput --settings=utility.build_settings --ignore converted_file.pdf
