import io
import json

import pytest
from django.contrib.sessions.models import Session
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, RequestFactory
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from extract.tests import _pdf_bytes
from utility.temp_files import StudioTemporaryFiles, cleanup


@pytest.fixture(autouse=True)
def studio_root(settings, tmp_path):
    settings.STUDIO_TEMP_ROOT = tmp_path
    settings.FILE_UPLOAD_MAX_MEMORY_SIZE = 0
    return tmp_path


def extract_result(client):
    response = client.post('/pdf-extraction/', {
        'document': SimpleUploadedFile('secret.pdf', _pdf_bytes()),
    })
    assert response.status_code == 200
    return reverse('extraction_download', args=[response.context['result_id']])


@pytest.mark.django_db
def test_result_requires_original_session_even_for_same_user(client, django_user_model):
    owner = django_user_model.objects.create_user(username='owner', email='owner@example.test')
    other = django_user_model.objects.create_user(username='other', email='other@example.test')
    client.force_login(owner)
    url = extract_result(client)
    assert Client().get(url).status_code == 404
    second = Client()
    second.force_login(owner)
    assert second.get(url).status_code == 404
    second.force_login(other)
    assert second.get(url).status_code == 404
    assert second.post(url).status_code == 404


@pytest.mark.django_db
def test_clear_is_csrf_protected_and_revokes_while_streaming(client, studio_root):
    url = extract_result(client)
    protected = Client(enforce_csrf_checks=True)
    protected.cookies = client.cookies.copy()
    assert protected.post(url).status_code == 403
    stream = client.get(url)
    assert stream.status_code == 200
    assert client.post(url).status_code == 302
    assert client.get(url).status_code == 410
    assert len(list(studio_root.glob('result-*'))) == 1
    stream.close()
    assert not list(studio_root.glob('result-*'))
    assert b'This result has expired.' in client.get(url).content


@pytest.mark.django_db
def test_logout_removes_results(client, django_user_model, studio_root):
    client.force_login(django_user_model.objects.create_user(username='owner'))
    url = extract_result(client)
    client.post(reverse('logout'))
    assert not list(studio_root.glob('result-*'))
    assert client.get(url).status_code == 404


@pytest.mark.django_db
def test_expired_session_cannot_download(client):
    url = extract_result(client)
    Session.objects.filter(session_key=client.session.session_key).update(expire_date=timezone.now())
    assert client.get(url).status_code == 404


@pytest.mark.django_db
def test_cleanup_command_preserves_active_download_and_reports_expired(client, studio_root):
    url = extract_result(client)
    first = client.get(url)
    metadata = next(studio_root.glob('result-*/metadata.json'))
    record = json.loads(metadata.read_text())
    record['expires'] = 1
    metadata.write_text(json.dumps(record))
    report = io.StringIO()
    call_command('cleanup_temp_files', dry_run=True, stdout=report)
    assert 'Expired directories: 1. Removed: 0.' in report.getvalue()
    assert cleanup() == (1, 0)
    assert b'This result has expired.' in client.get(url).content
    assert b''.join(first.streaming_content).startswith(b'%PDF-')
    first.close()
    assert not metadata.exists()
    assert client.get(url).status_code == 410


@pytest.mark.django_db
def test_stream_work_is_isolated_and_cleaned_on_response_close(client, studio_root):
    responses = [client.post('/convertor/pdf/', {
        'operation': 'rotate', 'angle': 90, 'files': SimpleUploadedFile('input.pdf', _pdf_bytes()),
    }) for _ in range(2)]
    assert all(item.status_code == 200 and item.streaming for item in responses)
    assert len(list(studio_root.glob('job-*'))) == 2
    assert len(list(studio_root.glob('job-*/versa-pdf-*/output.pdf'))) == 2
    assert not list(studio_root.glob('job-*/*.upload'))
    responses[0].close()  # Simulate disconnect before the first byte.
    assert len(list(studio_root.glob('job-*'))) == 1
    assert b''.join(responses[1].streaming_content).startswith(b'%PDF-')
    responses[1].close()
    assert not list(studio_root.glob('job-*'))


def test_invalid_disk_upload_leaves_no_workspace(client, studio_root):
    response = client.post('/pdf-extraction/', {'document': SimpleUploadedFile('invalid.pdf', b'invalid')})
    assert response.status_code == 400
    assert not list(studio_root.glob('job-*'))
    assert not list(studio_root.glob('result-*'))


def test_cleanup_removes_abandoned_job_but_preserves_unmanaged_files(studio_root):
    abandoned = studio_root / ('job-' + 'a' * 32)
    abandoned.mkdir()
    (abandoned / 'metadata.json').write_text('{"expires": 1}')
    (abandoned / 'intermediate.upload').write_bytes(b'data')
    unrelated = studio_root / 'legacy.pdf'
    unrelated.write_bytes(b'legacy')
    assert cleanup(dry_run=True) == (1, 0)
    assert abandoned.exists()
    assert cleanup() == (1, 1)
    assert not abandoned.exists()
    assert unrelated.read_bytes() == b'legacy'


def test_unexpected_error_cleans_spooled_upload(studio_root):
    def fail(request):
        assert request.FILES['files'].temporary_file_path()
        raise RuntimeError('Synthetic exception')

    request = RequestFactory().post('/jpgtopdf/', {'files': SimpleUploadedFile('input', b'input')})
    with pytest.raises(RuntimeError, match='Synthetic exception'):
        StudioTemporaryFiles(fail)(request)
    assert not list(studio_root.glob('job-*'))


@pytest.mark.django_db
def test_completed_jpeg_conversion_releases_job(client, studio_root):
    image = io.BytesIO()
    with Image.new('RGB', (32, 32)) as frame:
        frame.save(image, 'JPEG')
    response = client.post('/jpgtopdf/', {'files': SimpleUploadedFile('input.jpg', image.getvalue())})
    assert response.status_code == 200
    assert response['Cache-Control'] == 'private, no-store'
    assert b''.join(response.streaming_content).startswith(b'%PDF-')
    response.close()
    assert not list(studio_root.glob('job-*'))
