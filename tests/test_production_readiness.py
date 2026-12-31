import os
import secrets
import subprocess
import sys
from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.http import HttpResponse
from django.test import RequestFactory
from django.urls import reverse

from scripts.check_release_files import release_blockers
from users.models import ErrorReport
from utility.upload_limits import MultipartSizeLimit


def test_health_is_public_but_checks_host_and_never_caches(client):
    # Pytest's database blocker remains active for this test.
    response = client.get('/healthz/')
    assert response.status_code == 200
    assert response.content == b'ok\n'
    assert response['Cache-Control'] == 'no-store'
    assert client.head('/healthz/').content == b''
    assert client.post('/healthz/').status_code == 405
    assert client.get('/healthz/', HTTP_HOST='invalid.example').status_code == 400


@pytest.fixture
def production_env():
    env = os.environ.copy()
    env.update({
        'DJANGO_SETTINGS_MODULE': 'utility.production', 'RENDER': 'True',
        'RENDER_EXTERNAL_HOSTNAME': '',
        'DJANGO_DEBUG': 'False', 'DJANGO_SECRET_KEY': secrets.token_urlsafe(64),
        'DJANGO_ALLOWED_HOSTS': 'deploy.example.invalid', 'DJANGO_SECURE_HSTS_SECONDS': '31536000',
        'DJANGO_SESSION_COOKIE_SECURE': 'True', 'DJANGO_CSRF_COOKIE_SECURE': 'True',
        'DJANGO_SECURE_SSL_REDIRECT': 'True', 'DJANGO_TRUST_X_FORWARDED_PROTO': 'True',
        'VERSATOOLBOX_DATABASE_POOLED_URL': 'postgresql://versatoolbox_app:fixture@db.example.invalid/app?sslmode=verify-full',
        'GOOGLE_OAUTH_ENABLED': 'True', 'GOOGLE_ONLY_SIGN_IN': 'True',
        'GOOGLE_CLIENT_ID': 'fixture-client', 'GOOGLE_CLIENT_SECRET': 'fixture-secret',
    })
    return env


@pytest.mark.parametrize('override', [
    {'DJANGO_DEBUG': 'True'},
    {'DJANGO_SECRET_KEY': ''},
    {'DJANGO_ALLOWED_HOSTS': '*', 'RENDER_EXTERNAL_HOSTNAME': 'service.onrender.com'},
    {'DJANGO_ALLOWED_HOSTS': ''},
    {'RENDER_EXTERNAL_HOSTNAME': '.onrender.com'},
    {'RENDER_EXTERNAL_HOSTNAME': 'https://service.onrender.com'},
    {'RENDER_EXTERNAL_HOSTNAME': 'service.onrender.com.invalid'},
    {'DJANGO_SESSION_COOKIE_SECURE': 'False'},
    {'DJANGO_CSRF_COOKIE_SECURE': 'False'},
    {'DJANGO_SECURE_SSL_REDIRECT': 'False'},
    {'DJANGO_TRUST_X_FORWARDED_PROTO': 'False'},
    {'VERSATOOLBOX_DATABASE_POOLED_URL': ''},
    {'VERSATOOLBOX_DATABASE_POOLED_URL': 'postgresql://neondb_owner:fixture@db.example.invalid/app'},
    {'GOOGLE_CLIENT_SECRET': ''},
    {'GOOGLE_ONLY_SIGN_IN': 'False'},
    {},
])
def test_production_settings_fail_closed(override, production_env):
    env = {**production_env, **override}
    result = subprocess.run([sys.executable, '-c',
                             'from django.conf import settings; assert settings.SECURE_SSL_REDIRECT'],
                            cwd=Path(__file__).resolve().parents[1], env=env, capture_output=True)
    assert (result.returncode == 0) == (not override)
    if override:
        assert b'ImproperlyConfigured' in result.stderr


@pytest.mark.parametrize('configured_hosts', ['custom.example.invalid', ''])
def test_render_health_accepts_its_exact_runtime_hostname(production_env, configured_hosts):
    env = {
        **production_env,
        'DJANGO_ALLOWED_HOSTS': configured_hosts,
        'DJANGO_CSRF_TRUSTED_ORIGINS': 'https://custom.example.invalid',
        'RENDER_EXTERNAL_HOSTNAME': ' Service-123.onrender.com ',
    }
    script = """
import django
from django.conf import settings
from django.db import connections
from django.test import Client
import os

django.setup()
expected_hosts = ['service-123.onrender.com']
if os.environ['DJANGO_ALLOWED_HOSTS']:
    expected_hosts.insert(0, 'custom.example.invalid')
assert settings.ALLOWED_HOSTS == expected_hosts
assert settings.CSRF_TRUSTED_ORIGINS == ['https://custom.example.invalid']
client = Client()
for host in expected_hosts:
    result = client.get('/healthz/', HTTP_HOST=host)
    assert result.status_code == 200 and result.content == b'ok\\n', (host, result.status_code)
for host in ('other.onrender.com', 'service-123.onrender.com.invalid', 'localhost', 'versatoolbox-internal'):
    assert client.get('/healthz/', HTTP_HOST=host).status_code == 400, host
assert connections['default'].connection is None
"""
    result = subprocess.run([sys.executable, '-c', script],
                            cwd=Path(__file__).resolve().parents[1], env=env, capture_output=True)
    assert result.returncode == 0, result.stderr.decode(errors='replace')


def test_non_render_ignores_platform_hostname(production_env):
    env = {**production_env, 'RENDER': 'False', 'RENDER_EXTERNAL_HOSTNAME': 'service.onrender.com'}
    result = subprocess.run(
        [sys.executable, '-c',
         "from django.conf import settings; assert settings.ALLOWED_HOSTS == ['deploy.example.invalid']"],
        cwd=Path(__file__).resolve().parents[1], env=env, capture_output=True,
    )
    assert result.returncode == 0, result.stderr.decode(errors='replace')


def test_release_guard_keeps_source_and_rejects_private_paths():
    private = [
        'db.sqlite3', 'old.db', 'data.sqlite-wal', 'data.sqlite3-shm', 'export.sql',
        'extract/media/documents/legacy.pdf', 'media/report.png', 'export.zip', 'private.tar.gz', 'snapshot.7z',
        '.ENV.production', 'app/__pycache__/code.pyc', 'bundle.PEM', 'root.crt',
        'certificates/client.pfx', '.ssh/id_ed25519', 'credentials.json',
        'client_secret_fixture.json', 'service-account.json', 'tokens.json',
        'screenshots/page.png', 'Screenshot_001.JPG', 'local-db-backups/notes.txt',
    ]
    source = ['.env.example', 'static/css/versa.css', 'users/models.py',
              'convertor/static/icons/upload.png', 'food_explorer/data/geonames-places.tsv.gz']
    assert list(release_blockers([*private, *source])) == private


def test_multipart_boundary_is_enforced_before_view(settings):
    settings.MAX_UPLOAD_SIZE = 10 * 1024 * 1024
    allowed = settings.MAX_UPLOAD_SIZE + 128 * 1024
    factory = RequestFactory()
    limit = MultipartSizeLimit(lambda request: HttpResponse(status=204))
    for length, status in ((allowed, 204), (allowed + 1, 413)):
        request = factory.generic('POST', '/images/batch/', data=b'x', content_type='multipart/form-data; boundary=test',
                                  CONTENT_LENGTH=str(length))
        assert limit(request).status_code == status


def test_cricket_feed_rejects_moved_provider_response(monkeypatch):
    from contextlib import nullcontext

    import requests
    from qr_maker.cricket_views import BOARD, _get_json

    response = requests.Response()
    response.status_code = 302

    def get(url, **kwargs):
        assert url == BOARD
        assert kwargs['allow_redirects'] is False
        return nullcontext(response)

    monkeypatch.setattr(requests, 'get', get)
    with pytest.raises(ValueError, match='provider unavailable'):
        _get_json(BOARD)


def test_word_upload_unavailable_on_render(client, monkeypatch):
    monkeypatch.setattr('convertor.views._word_conversion_available', lambda: False)
    page = client.get('/doctopdf/')
    assert b'Export the document as a PDF' in page.content
    assert b'type="file"' not in page.content
    assert client.post('/doctopdf/', {}).status_code == 501
    assert b'Unavailable here. Requires Microsoft Word' in client.get('/convertor/').content


@pytest.mark.django_db
def test_ephemeral_production_accepts_text_reports_only(client, settings, django_user_model):
    settings.REPORT_ATTACHMENTS_ENABLED = False
    client.force_login(django_user_model.objects.create_user('reporter', email='reporter@example.test'))
    url = reverse('error_report')
    assert b'type="file"' not in client.get(url).content
    data = {'name': 'Reporter', 'error_message': 'Reproduction steps'}
    failed = client.post(url, {**data, 'screenshot': SimpleUploadedFile('sample.png', b'test')})
    assert failed.status_code == 400
    assert b'Reproduction steps' in failed.content
    assert not ErrorReport.objects.exists()
    assert client.post(url, data).status_code == 302
    assert not ErrorReport.objects.get().screenshot


def test_production_request_log_drops_request_data_and_exception_message():
    import logging
    from types import SimpleNamespace

    from utility.request_logging import PrivateRequestFormatter

    record = logging.LogRecord('django.request', logging.ERROR, __file__, 1,
                               'GET %s', ('/private/id?code=fixture',), None)
    record.request = SimpleNamespace(resolver_match=SimpleNamespace(view_name='studio_download'))
    record.status_code = 500
    record.exc_info = (ValueError, ValueError('private object name'), None)
    assert PrivateRequestFormatter().format(record) == (
        'ERROR django.request status=500 route=studio_download exception=ValueError'
    )


@pytest.mark.parametrize(('message', 'category'), [
    ('SSL error: certificate verify failed', 'certificate_verification'),
    ('server certificate for example.invalid does not match host name', 'certificate_verification'),
    ('root certificate file could not be read', 'certificate_configuration'),
    ('password authentication failed', 'authentication'),
    ('could not translate host name', 'dns'),
    ('connection timeout expired', 'connection_timeout'),
    ('channel binding required but not supported', 'channel_binding'),
    ('connection refused', 'connection_unavailable'),
    ('unclassified server error', 'other'),
])
def test_production_request_log_classifies_database_failure_without_details(message, category):
    import logging
    from types import SimpleNamespace

    from django.db import OperationalError
    from psycopg import OperationalError as DriverError

    from utility.request_logging import PrivateRequestFormatter

    private_detail = 'sensitive-fixture'
    error = OperationalError(private_detail)
    error.__cause__ = DriverError(f'{message}: {private_detail}')
    record = logging.LogRecord('django.request', logging.ERROR, __file__, 1,
                               'Private request details: %s', (private_detail,),
                               (type(error), error, None))
    record.status_code = 500
    record.request = SimpleNamespace(resolver_match=SimpleNamespace(view_name='google_login'))
    assert PrivateRequestFormatter().format(record) == (
        f'ERROR django.request status=500 route=google_login exception=OperationalError db_failure={category}'
    )


def test_database_failure_uses_authentication_sqlstate_with_localized_message():
    from django.db import OperationalError
    from psycopg.errors import InvalidPassword

    from utility.request_logging import _database_failure

    error = OperationalError('database error')
    error.__cause__ = InvalidPassword('message with no English authentication marker')
    assert _database_failure(error) == 'authentication'
