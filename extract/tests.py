import fitz
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse

from extract.services import DocumentProcessingError, extract_pdf_text


def _pdf_bytes(page_count=1):
    document = fitz.open()
    for page_number in range(page_count):
        page = document.new_page()
        page.insert_text((72, 72), f'Page {page_number + 1}')
    data = document.tobytes()
    document.close()
    return data


def test_pdf_extraction_reads_text_without_storing_a_temp_file():
    uploaded = SimpleUploadedFile('sample.pdf', _pdf_bytes())

    assert extract_pdf_text(uploaded) == 'Page 1'
    assert uploaded.tell() == 0


def test_pdf_extraction_rejects_page_limit():
    uploaded = SimpleUploadedFile('sample.pdf', _pdf_bytes(page_count=2))

    with override_settings(MAX_DOCUMENT_PAGES=1), pytest.raises(DocumentProcessingError):
        extract_pdf_text(uploaded)


def test_upload_size_is_enforced():
    uploaded = SimpleUploadedFile('sample.pdf', _pdf_bytes())

    with override_settings(MAX_UPLOAD_SIZE=1), pytest.raises(DocumentProcessingError):
        extract_pdf_text(uploaded)


@pytest.mark.django_db
def test_extraction_returns_private_download_without_persisting_document(client, settings, tmp_path):
    from extract.models import ExtractedData

    settings.STUDIO_TEMP_ROOT = tmp_path
    data = _pdf_bytes()
    response = client.post('/pdf-extraction/', {
        'document': SimpleUploadedFile('private.pdf', data),
    })

    assert response.status_code == 200
    assert b'Page 1' in response.content
    assert b'data:application/pdf;base64,' not in response.content
    assert b'private.pdf' not in response.content
    assert b'Please download your results before leaving.' in response.content
    url = reverse('extraction_download', args=[response.context['result_id']])
    for _ in range(2):
        download = client.get(url)
        assert download.status_code == 200
        assert download['Cache-Control'] == 'private, no-store'
        assert b''.join(download.streaming_content) == data
        download.close()
    assert response['Cache-Control'] == 'private, no-store'
    assert not ExtractedData.objects.exists()
    assert client.get('/media/documents/private.pdf').status_code == 404


@pytest.mark.django_db
def test_pdf_without_selectable_text_explains_limitation(client, settings, tmp_path):
    settings.STUDIO_TEMP_ROOT = tmp_path
    with fitz.open() as document:
        document.new_page()
        response = client.post('/pdf-extraction/', {
            'document': SimpleUploadedFile('scan.pdf', document.tobytes()),
            'scan': 'on',
        })
    assert response.status_code == 200
    assert b'no selectable text' in response.content
