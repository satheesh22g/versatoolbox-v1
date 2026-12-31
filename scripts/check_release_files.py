"""Refuse to build a checkout containing known private or generated artifacts."""
import subprocess
import sys
from pathlib import PurePosixPath


def release_blockers(paths):
    for name in paths:
        path = PurePosixPath(name)
        parts = {part.casefold() for part in path.parts}
        if (parts.intersection({'media', 'uploaded_files', '__pycache__', '.venv', 'venv', 'staticfiles',
                                '.versatool_env', 'node_modules', 'local-db-backups', 'screenshots'})
                or path.suffix.casefold() in {'.sqlite', '.sqlite3', '.db', '.pyc', '.pyo', '.key', '.p12', '.pfx'}
                or path.as_posix().casefold() == 'convertor/static/icons/converted_file.pdf'
                or (path.name.casefold().startswith('.env') and path.name != '.env.example')):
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
