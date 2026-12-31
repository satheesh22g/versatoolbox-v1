from io import BytesIO
from zipfile import ZipFile

import fitz
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image


def _jpeg_upload(name='sample.jpg'):
    image_bytes = BytesIO()
    Image.new('RGB', (20, 20), color='white').save(image_bytes, format='JPEG')
    return SimpleUploadedFile(name, image_bytes.getvalue(), content_type='image/jpeg')


def _pdf_upload():
    document = fitz.open()
    document.new_page().insert_text((72, 72), 'Sample')
    data = document.tobytes()
    document.close()
    return SimpleUploadedFile('sample.pdf', data, content_type='application/pdf')


def test_jpeg_to_pdf_streams_converted_file(client):
    response = client.post(reverse('index') + 'jpgtopdf/', {'files': [_jpeg_upload()]})

    assert response.status_code == 200
    pdf_bytes = b''.join(response.streaming_content)
    with fitz.open(stream=pdf_bytes, filetype='pdf') as document:
        assert document.page_count == 1


def test_pdf_to_jpeg_streams_zip_and_cleans_temporary_output(client):
    response = client.post(reverse('index') + 'pdftojpg/', {'files': _pdf_upload()})

    assert response.status_code == 200
    with ZipFile(BytesIO(b''.join(response.streaming_content))) as archive:
        assert archive.namelist() == ['page-1.jpg']


def test_converter_rejects_non_image_content(client):
    bad_file = SimpleUploadedFile('sample.jpg', b'not an image', content_type='image/jpeg')

    response = client.post(reverse('index') + 'jpgtopdf/', {'files': [bad_file]})

    assert response.status_code == 400

def test_document_studio_reorders_pages(client, db):
    import fitz
    from django.core.files.uploadedfile import SimpleUploadedFile

    with fitz.open() as document:
        for label in ('First page', 'Second page'):
            document.new_page().insert_text((36, 50), label)
        data = document.tobytes()
    response = client.post('/convertor/pdf/', {
        'operation': 'select', 'selection': '2,1',
        'files': SimpleUploadedFile('sample.pdf', data),
    })
    assert response.status_code == 200
    assert 'attachment' in response['Content-Disposition']
    with fitz.open(stream=b''.join(response.streaming_content), filetype='pdf') as result:
        assert 'Second page' in result[0].get_text()
        assert 'First page' in result[1].get_text()
    response.close()

