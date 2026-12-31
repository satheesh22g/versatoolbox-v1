from io import BytesIO
from zipfile import ZipFile

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image


def upload(format='PNG', size=(120, 80), mode='RGB', color='red', **options):
    with Image.new(mode, size, color) as image, BytesIO() as buffer:
        image.save(buffer, format, **options)
        return SimpleUploadedFile(f'fixture.{format.lower()}', buffer.getvalue())


def output(response):
    assert response.status_code == 200, response.content[:300]
    return Image.open(BytesIO(response.content))


def test_resize_and_exact_crop(client):
    fit = client.post('/images/resize/', {'files': upload(), 'width': 45, 'height': 50, 'resize_mode': 'fit'})
    with output(fit) as image:
        assert image.size == (45, 30)
    cropped = client.post('/images/crop/', {'files': upload(), 'x': 25, 'crop_width': 50, 'crop_height': 50})
    with output(cropped) as image:
        assert image.size == (60, 40)


def test_exif_orientation_and_metadata_strip(client):
    exif = Image.Exif()
    exif[274] = 6
    exif[271] = 'Example camera'
    inspect = client.post('/images/metadata/', {'files': upload('JPEG', exif=exif), 'inspect': '1'})
    assert inspect.json()['camera'] == 'Example camera'
    assert inspect.json()['width'] == 80
    response = client.post('/images/metadata/', {'files': upload('JPEG', exif=exif)})
    with output(response) as image:
        assert image.size == (80, 120)
        assert not image.getexif()
    assert response['Cache-Control'] == 'private, no-store'


def test_transparency_rotation_and_watermark(client):
    convert = client.post('/images/convert/', {'files': upload(mode='RGBA', color=(0, 0, 0, 0)),
                                                'format': 'JPEG', 'background': '#00ff00'})
    with output(convert) as image:
        r, g, b = image.getpixel((0, 0))
        assert g > 250 and r < 5 and b < 5
    with output(client.post('/images/rotate/', {'files': upload(), 'rotation': 90, 'flip_y': 'on'})) as image:
        assert image.size == (80, 120)
    stamp = client.post('/images/watermark/', {'files': upload(), 'logo': upload(size=(12, 12), color='blue'),
                                                'position': 'top-left', 'opacity': 100, 'margin': 3})
    with output(stamp) as image:
        assert image.getpixel((4, 4))[:3] == (0, 0, 255)
        assert image.getpixel((0, 0))[:3] == (255, 0, 0)


@pytest.mark.parametrize('format', ['JPEG', 'WEBP', 'PNG', 'BMP', 'TIFF'])
def test_formats(client, format):
    response = client.post('/images/convert/', {'files': upload(), 'format': format})
    with output(response) as image:
        assert image.format == format


def test_size_limit_reports_actual_bytes(client):
    import json

    for target in ('1', '.1'):
        response = client.post('/images/compress/', {'files': upload('JPEG', (900, 600)),
                               'format': 'JPEG', 'target_kb': target, 'allow_shrink': 'on'})
        with output(response) as image:
            assert image.width <= 900
        info = json.loads(response['X-Image-Studio'])
        assert info['bytes'] == len(response.content)
        assert info['target_met'] == (len(response.content) <= float(target) * 1024)


def test_print_sheet_and_signature(client):
    response = client.post('/images/passport/', {'files': upload(), 'width': 35, 'height': 45,
                           'unit': 'mm', 'dpi': 150, 'sheet': 'on', 'format': 'PNG'})
    with output(response) as image:
        assert image.size == (1240, 1754)
        assert image.info['dpi'] == pytest.approx((150, 150), abs=.02)
        assert image.getpixel((40, 40)) == (255, 0, 0)
    response = client.post('/images/signature/', {'files': upload(), 'width': 100, 'height': 100,
                                                'format': 'PNG', 'grayscale': 'on'})
    with output(response) as image:
        assert image.mode == 'L'
        assert image.size == (100, 67)


@pytest.mark.django_db
def test_batch_zip_contains_only_valid_files(client):
    import json

    response = client.post('/images/batch/', {'files': [upload(), SimpleUploadedFile('not.png', b'bad'), upload()],
                           'action': 'convert', 'format': 'WEBP', 'prefix': 'batch'})
    assert response.status_code == 200
    body = b''.join(response.streaming_content)
    response.close()
    with ZipFile(BytesIO(body)) as archive:
        assert archive.namelist() == ['batch-1.webp', 'batch-3.webp', 'results.json']
        assert json.loads(archive.read('results.json'))[1]['error']


def test_upload_validation_and_limits(client, settings):
    invalid = client.post('/images/crop/', {'files': SimpleUploadedFile('image.png', b'bad')})
    assert invalid.status_code == 400
    invalid_crop = client.post('/images/crop/', {'files': upload(), 'x': 10})
    assert invalid_crop.status_code == 400
    settings.MAX_IMAGE_PIXELS = 50
    assert client.post('/images/resize/', {'files': upload()}).status_code == 400
    settings.MAX_UPLOAD_SIZE = 100
    assert client.post('/images/resize/', {'files': upload()}).status_code == 400


def test_png_transparency_and_text_metadata_removal(client):
    from PIL.PngImagePlugin import PngInfo

    tags = PngInfo()
    tags.add_text('Description', 'private fixture')
    response = client.post('/images/metadata/', {
        'files': upload(mode='RGBA', color=(10, 20, 30, 0), pnginfo=tags),
    })
    with output(response) as image:
        assert image.getpixel((0, 0))[3] == 0
        assert 'Description' not in image.info


def test_animation_rejected_and_upload_requires_csrf(client):
    from django.test import Client

    with Image.new('RGB', (20, 20), 'red') as first, Image.new('RGB', (20, 20), 'blue') as second, BytesIO() as buf:
        first.save(buf, 'PNG', save_all=True, append_images=[second], duration=100)
        image = SimpleUploadedFile('animated.png', buf.getvalue())
    response = client.post('/images/convert/', {'files': image, 'format': 'PNG'})
    assert response.status_code == 400
    assert 'Animated' in response.json()['error']
    protected = Client(enforce_csrf_checks=True)
    assert protected.post('/images/resize/', {'files': upload()}).status_code == 403


def test_compression_can_preserve_exif_without_reinstating_orientation(client):
    exif = Image.Exif()
    exif[274] = 6
    exif[271] = 'Example camera'
    response = client.post('/images/compress/', {
        'files': upload('JPEG', exif=exif), 'format': 'JPEG', 'keep_exif': 'on',
    })
    with output(response) as image:
        assert image.size == (80, 120)
        assert image.getexif()[271] == 'Example camera'
        assert image.getexif().get(274, 1) == 1


def test_body_limit_rejects_multipart_before_parsing(client, settings):
    from django.test import RequestFactory
    from utility.upload_limits import MultipartSizeLimit

    settings.MAX_UPLOAD_SIZE = 100
    request = RequestFactory().post('/images/resize/', {}, CONTENT_LENGTH='300000')
    def unexpected(_request):
        raise AssertionError('Oversized upload reached downstream middleware')
    assert MultipartSizeLimit(unexpected)(request).status_code == 413
