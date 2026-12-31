"""Refuse to build a checkout containing known private or generated artifacts."""
import subprocess
import sys
from pathlib import PurePosixPath


PRIVATE_DIRECTORIES = {
    'media', 'uploaded_files', '__pycache__', '.pytest_cache', '.ruff_cache',
    '.mypy_cache', '.venv', 'venv', '.versatool_env', 'node_modules',
    'staticfiles', 'backup', 'backups', 'local-db-backups', 'screenshots', 'tmp', 'temp',
    '.aws', '.ssh', '.gnupg', '.ipynb_checkpoints', 'credentials', 'secrets', 'certificates',
}
PRIVATE_SUFFIXES = {
    '.sqlite', '.sqlite3', '.db', '.db3', '.sql', '.dump',
    '.key', '.pem', '.crt', '.cer', '.der', '.p12', '.pfx', '.p7b', '.p7c',
    '.jks', '.keystore', '.bak', '.backup', '.log', '.pyc', '.pyo',
    '.pdf', '.zip', '.tar', '.tgz', '.7z', '.rar', '.docx', '.xlsx', '.pptx', '.ipynb',
}
PRIVATE_FILENAMES = {
    'credentials', 'secrets', 'tokens.json', '.npmrc', '.pypirc', '.netrc',
}


def release_blockers(paths):
    for name in paths:
        path = PurePosixPath(name)
        filename = path.name.casefold()
        directories = {part.casefold() for part in path.parts[:-1]}
        credential_json = filename.endswith('.json') and filename.startswith(
            ('client_secret', 'service-account', 'service_account'),
        )
        screenshot = filename.startswith('screenshot') and path.suffix.casefold() in {
            '.png', '.jpg', '.jpeg',
        }
        if (
            directories & PRIVATE_DIRECTORIES
            or path.suffix.casefold() in PRIVATE_SUFFIXES
            or (path.suffix.casefold() == '.gz' and name != 'food_explorer/data/geonames-places.tsv.gz')
            or filename in PRIVATE_FILENAMES
            or filename.startswith(('credentials.', 'secrets.', 'id_rsa', 'id_ed25519'))
            or any(marker in filename for marker in ('.sqlite-', '.sqlite3-', '.db-', '.db3-'))
            or credential_json
            or screenshot
            or (filename.startswith('.env') and path.name != '.env.example')
        ):
            yield name


def main():
    try:
        raw = subprocess.check_output(['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard'])
    except (OSError, subprocess.CalledProcessError):
        print('Release guard requires an inspectable Git checkout.', file=sys.stderr)
        return 1
    blocked = sorted(set(release_blockers(filter(None, raw.decode('utf-8').split('\0')))))
    if blocked:
        print(f'Release blocked by {len(blocked)} private or generated paths in the Git index or checkout.',
              file=sys.stderr)
        print('Preserve the originals privately and review the repository inventory before deployment.',
              file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
