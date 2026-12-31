"""Private, bounded Studio scratch space and session-owned PDF downloads."""
import hashlib
import json
import logging
import os
import re
import shutil
import tempfile
import time
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.files import File
from django.core.files.uploadedfile import TemporaryUploadedFile, UploadedFile
from django.core.files.uploadhandler import FileUploadHandler, TemporaryFileUploadHandler
from django.http import HttpResponse

logger = logging.getLogger(__name__)
_work = ContextVar('studio_temp_work', default=None)
_next_cleanup = 0
_scan_offset = 0
_SESSION_KEY = 'studio_download_owner'
_SCOPE = ('/images/', '/convertor/', '/extract/', '/pdf-extraction/',
          '/jpgtopdf/', '/pdftojpg/', '/doctopdf/', '/plagiarism/')
_ENTRY = re.compile(r'(job|result)-[a-f0-9]{32}')
_MAX_RESULTS = 32
_MAX_JOBS = 3


def work_directory():
    return _work.get()


def root():
    identifier = hashlib.sha256(os.fsencode(settings.BASE_DIR)).hexdigest()[:12]
    directory = Path(settings.STUDIO_TEMP_ROOT or
                     Path(tempfile.gettempdir()) / f'versatoolbox-studio-{identifier}').resolve()
    if any(directory.is_relative_to(Path(public).resolve())
           for public in (settings.MEDIA_ROOT, settings.STATIC_ROOT)):
        raise ImproperlyConfigured('Studio temporary storage must be outside media and static roots.')
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    return directory


def _lock(path, *, blocking=False):
    handle = path.open('a+b')
    try:
        if os.name == 'nt':
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK if blocking else msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
    except OSError:
        handle.close()
        if blocking:
            raise
        return None
    return handle


@contextmanager
def _guard(directory):
    with _lock(directory / '.guard', blocking=True):
        yield


def _entries(directory):
    return [path for path in directory.iterdir()
            if _ENTRY.fullmatch(path.name) and not path.is_symlink() and path.is_dir()]


def _metadata(path):
    try:
        return json.loads((path / 'metadata.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def _remove(path):
    try:
        shutil.rmtree(path)
    except FileNotFoundError:
        pass
    except OSError:
        logger.warning('Studio temporary directory cleanup will be retried.')


def _delete_idle(path):
    lease = _lock(path / '.lease')
    if lease is None:
        return False
    lease.close()
    _remove(path)
    return not path.exists()


def cleanup(*, dry_run=False, limit=None):
    """Return numbers of expired candidates and removed directories."""
    global _scan_offset
    directory = root()
    expired = removed = 0
    now = time.time()
    with _guard(directory):
        entries = sorted(_entries(directory))
        if entries and limit is not None:
            start = _scan_offset % len(entries)
            entries = (entries[start:] + entries[:start])[:limit]
            _scan_offset += len(entries)
        for path in entries:
            deadline = _metadata(path).get('expires', 0)
            if deadline > now and not (path / '.revoked').exists():
                continue
            expired += 1
            if not dry_run:
                removed += _delete_idle(path)
    return expired, removed


def opportunistic_cleanup():
    global _next_cleanup
    now = time.monotonic()
    if now >= _next_cleanup:
        _next_cleanup = now + 30
        try:
            cleanup(limit=12)
        except OSError:
            logger.warning('Studio temporary cleanup could not run.')


def _owner(request, *, create=False):
    token = request.session.get(_SESSION_KEY)
    if token is None and create:
        token = uuid4().hex
        request.session[_SESSION_KEY] = token
    return token


def _write_metadata(path, metadata):
    (path / 'metadata.json').write_text(json.dumps(metadata), encoding='utf-8')


def store_pdf(request, upload):
    """Keep one validated upload available to this session for repeat downloads."""
    owner = _owner(request, create=True)
    directory = root()
    identifier = uuid4()
    path = directory / f'result-{identifier.hex}'
    created = time.time()
    expires = created + min(settings.STUDIO_TEMP_RETENTION_SECONDS, request.session.get_expiry_age())
    metadata = {'owner': owner, 'user': str(request.user.pk), 'created': created, 'expires': expires,
                'size': upload.size}
    with _guard(directory):
        results = [item for item in _entries(directory) if item.name.startswith('result-')]
        owned = [item for item in results if _metadata(item).get('owner') == owner]
        for old in sorted(owned, key=lambda item: _metadata(item).get('created', 0))[:-3]:
            (old / '.revoked').touch()
            if _delete_idle(old):
                results.remove(old)
        if len(results) >= _MAX_RESULTS:
            raise OSError('Studio temporary storage is busy.')
        path.mkdir(mode=0o700)
        try:
            _write_metadata(path, metadata)
            lease = _lock(path / '.lease', blocking=True)
        except BaseException:
            _remove(path)
            raise
    try:
        with (path / 'document.pdf').open('xb') as target:
            for chunk in upload.chunks():
                target.write(chunk)
    except BaseException:
        with _guard(directory):
            lease.close()
            if path.is_dir():
                _remove(path)
        raise
    lease.close()
    recent = request.session.get('studio_download_ids', [])
    request.session['studio_download_ids'] = [*recent[-7:], identifier.hex]
    return identifier, metadata


def access_pdf(request, identifier, *, clear=False):
    """Return (status, open file). Hold the file lease for a streaming response."""
    owner = _owner(request)
    if not owner:
        return 404, None
    directory = root()
    path = directory / f'result-{identifier.hex}'
    with _guard(directory):
        metadata = _metadata(path) if path.is_dir() and not path.is_symlink() else {}
        if not metadata and identifier.hex in request.session.get('studio_download_ids', []):
            return (204 if clear else 410), None
        if metadata.get('owner') != owner or metadata.get('user') != str(request.user.pk):
            return 404, None
        if clear or (path / '.revoked').exists() or metadata['expires'] <= time.time():
            (path / '.revoked').touch()
            _delete_idle(path)
            return (204 if clear else 410), None
        lease = _lock(path / '.lease')
        if lease is None:
            return 409, None
        try:
            file = (path / 'document.pdf').open('rb')
        except OSError:
            lease.close()
            return 410, None
        return 200, _LeasedDownload(file, lease, path)


class _LeasedDownload(File):
    def __init__(self, file, lease, path):
        super().__init__(file, name='document.pdf')
        self.lease = lease
        self.path = path

    def close(self):
        if self.lease.closed:
            return
        try:
            super().close()
        finally:
            self.lease.close()
            with _guard(self.path.parent):
                if self.path.is_dir() and ((self.path / '.revoked').exists() or
                                           _metadata(self.path).get('expires', 0) <= time.time()):
                    _delete_idle(self.path)


def clear_session(sender, request, **kwargs):
    if request is None or not (owner := _owner(request)):
        return
    try:
        directory = root()
        with _guard(directory):
            for path in _entries(directory):
                if path.name.startswith('result-') and _metadata(path).get('owner') == owner:
                    (path / '.revoked').touch()
                    _delete_idle(path)
    except OSError:
        logger.warning('Studio logout cleanup will be retried at expiration.')


class _StudioUpload(TemporaryUploadedFile):
    def __init__(self, name, content_type, size, charset, content_type_extra=None):
        # Native PDF readers need to reopen the file by name on Windows.
        file = tempfile.NamedTemporaryFile(dir=work_directory(), suffix='.upload', delete=False)
        UploadedFile.__init__(self, file, name, content_type, size, charset, content_type_extra)

    def close(self):
        try:
            super().close()
        finally:
            Path(self.temporary_file_path()).unlink(missing_ok=True)


class _StudioUploadHandler(TemporaryFileUploadHandler):
    def new_file(self, *args, **kwargs):
        FileUploadHandler.new_file(self, *args, **kwargs)
        self.file = _StudioUpload(self.file_name, self.content_type, 0, self.charset, self.content_type_extra)


class StudioTemporaryFiles:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        opportunistic_cleanup()
        if not request.path_info.startswith(_SCOPE):
            return self.get_response(request)
        if request.method != 'POST' or request.content_type != 'multipart/form-data':
            response = self.get_response(request)
            response['Cache-Control'] = 'private, no-store'
            return response

        directory = root()
        path = directory / f'job-{uuid4().hex}'
        try:
            with _guard(directory):
                if sum(item.name.startswith('job-') for item in _entries(directory)) >= _MAX_JOBS:
                    return HttpResponse('File processing is busy. Try again shortly.', status=503,
                                        headers={'Cache-Control': 'private, no-store'})
                path.mkdir(mode=0o700)
                created = time.time()
                try:
                    _write_metadata(path, {'created': created,
                                           'expires': created + settings.STUDIO_TEMP_RETENTION_SECONDS})
                    lease = _lock(path / '.lease', blocking=True)
                except BaseException:
                    _remove(path)
                    raise
        except OSError:
            return HttpResponse('Temporary file processing is unavailable.', status=503,
                                headers={'Cache-Control': 'private, no-store'})

        def release():
            with _guard(directory):
                lease.close()
                _remove(path)

        token = _work.set(path)
        response = None
        try:
            request.upload_handlers = [
                _StudioUploadHandler(request) if type(handler) is TemporaryFileUploadHandler else handler
                for handler in request.upload_handlers
            ]
            response = self.get_response(request)
            response['Cache-Control'] = 'private, no-store'
            return response
        finally:
            _work.reset(token)
            try:
                request.close()
            finally:
                if response is not None and response.streaming:
                    response._resource_closers.append(release)
                else:
                    release()
