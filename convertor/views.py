import sys
from tempfile import SpooledTemporaryFile, TemporaryDirectory
from pathlib import Path
from zipfile import ZipFile

from django.conf import settings
from django.http import FileResponse, HttpResponse
from django.shortcuts import render

from extract.services import DocumentProcessingError, open_uploaded_pdf
from utility.temp_files import work_directory


def convert_home(request):
    from .studio_catalog import GROUPS
    return render(request, 'convert_index.html', {'document_groups': GROUPS,
                                                  'word_available': _word_conversion_available()})


class InvalidUpload(ValueError):
    pass


def _convert(request, template, handler, filename, content_type, multiple=False):
    if request.method != 'POST':
        return render(request, template)
    files = request.FILES.getlist('files')
    if not files or len(files) > (20 if multiple else 1):
        return HttpResponse('Choose a valid number of files.', status=400, content_type='text/plain')
    if sum(file.size for file in files) > settings.MAX_UPLOAD_SIZE:
        return HttpResponse('The upload exceeds the size limit.', status=400, content_type='text/plain')
    output = SpooledTemporaryFile(max_size=1024 * 1024, dir=work_directory())
    try:
        handler(files, output)
        if output.tell() > settings.MAX_CONVERSION_OUTPUT_SIZE:
            raise InvalidUpload('The output exceeds the size limit.')
        output.seek(0)
        return FileResponse(output, as_attachment=True, filename=filename, content_type=content_type)
    except (InvalidUpload, DocumentProcessingError) as error:
        output.close()
        return HttpResponse(str(error), status=400, content_type='text/plain')
    except (ValueError, OSError, RuntimeError):
        output.close()
        return HttpResponse('The supplied files could not be converted.', status=400, content_type='text/plain')
    except BaseException:
        output.close()
        raise


def _jpeg_pdf(files, output):
    import img2pdf
    from PIL import Image

    total_pixels = 0
    for file in files:
        with Image.open(file) as image:
            pixels = image.width * image.height
            total_pixels += pixels
            if image.format != 'JPEG' or pixels > settings.MAX_IMAGE_PIXELS:
                raise InvalidUpload('Choose JPEG images within the dimension limit.')
            if total_pixels > settings.MAX_CONVERSION_TOTAL_PIXELS:
                raise InvalidUpload('The images exceed the combined dimension limit.')
            image.verify()
        file.seek(0)
    layout = img2pdf.get_layout_fun((img2pdf.mm_to_pt(210), img2pdf.mm_to_pt(297)))
    img2pdf.convert(*files, outputstream=output, layout_fun=layout)


def _pdf_images(files, output):
    from io import BytesIO

    import pymupdf as fitz
    from PIL import Image
    total_pixels = 0
    with open_uploaded_pdf(files[0]) as document, ZipFile(output, 'w') as archive:
        for index, page in enumerate(document, start=1):
            rect = page.rect.irect
            pixels = rect.width * rect.height
            total_pixels += pixels
            if pixels > settings.MAX_IMAGE_PIXELS or total_pixels > settings.MAX_CONVERSION_TOTAL_PIXELS:
                raise InvalidUpload('The PDF exceeds the image dimension limit.')
            pixmap = page.get_pixmap(colorspace=fitz.csRGB)
            with BytesIO() as buffer, Image.frombytes('RGB', (pixmap.width, pixmap.height),
                                                      pixmap.samples_mv) as image:
                image.save(buffer, format='JPEG', quality=75)
                encoded = buffer.getvalue()
            if output.tell() + len(encoded) > settings.MAX_CONVERSION_OUTPUT_SIZE:
                raise InvalidUpload('The output exceeds the size limit.')
            archive.writestr(f'page-{index}.jpg', encoded)
            if output.tell() > settings.MAX_CONVERSION_OUTPUT_SIZE:
                raise InvalidUpload('The output exceeds the size limit.')


def _docx_pdf(files, output):
    from shutil import copyfileobj
    from zipfile import BadZipFile
    from docx2pdf import convert

    upload = files[0]
    try:
        with ZipFile(upload) as archive:
            entries = archive.infolist()
            if (len(entries) > 1000 or sum(entry.file_size for entry in entries) > 50 * 1024 * 1024
                    or not {'[Content_Types].xml', 'word/document.xml'}.issubset(archive.namelist())):
                raise InvalidUpload('Choose a valid DOCX within the processing limit.')
    except BadZipFile as error:
        raise InvalidUpload('Choose a valid DOCX file.') from error
    upload.seek(0)
    with TemporaryDirectory(prefix='versatoolbox-convert-', dir=work_directory()) as directory:
        source = Path(directory) / 'source.docx'
        target = Path(directory) / 'output.pdf'
        with source.open('wb') as destination:
            copyfileobj(upload, destination)
        convert(str(source), str(target))
        if target.stat().st_size > settings.MAX_CONVERSION_OUTPUT_SIZE:
            raise InvalidUpload('The output exceeds the size limit.')
        with target.open('rb') as result:
            copyfileobj(result, output)


def jpg_to_pdf(request):
    return _convert(request, 'jpgtopdf.html', _jpeg_pdf, 'converted_file.pdf', 'application/pdf', multiple=True)


def pdf_to_jpg(request):
    return _convert(request, 'pdftojpg.html', _pdf_images, 'converted_images.zip', 'application/zip')


def _word_conversion_available():
    return sys.platform in ('win32', 'darwin')


def docx_to_pdf(request):
    if not _word_conversion_available():
        return render(request, 'doctopdf.html', {'word_unavailable': True},
                      status=501 if request.method == 'POST' else 200)
    return _convert(request, 'doctopdf.html', _docx_pdf, 'converted_file.pdf', 'application/pdf')

def pdf_studio(request):
    from django import forms
    from django.http import FileResponse
    from .pdf_studio import process_pdfs
    from extract.services import DocumentProcessingError

    class Parameters(forms.Form):
        operation = forms.ChoiceField(choices=[
            ('merge', 'Merge PDFs'), ('split', 'Split into individual pages'),
            ('select', 'Extract or reorder pages'), ('rotate', 'Rotate pages'),
            ('compress', 'Optimize without reducing image quality'), ('inspect', 'Inspect metadata'),
        ])
        selection = forms.CharField(label='Pages or ranges, in output order', max_length=250, required=False)
        angle = forms.TypedChoiceField(label='Rotation', choices=[(90, '90 degrees'), (180, '180 degrees'), (270, '270 degrees')], coerce=int, required=False)

    form = Parameters(request.POST if request.method == 'POST' else None, initial={'operation': request.GET.get('operation')})
    info = None
    if form.is_valid():
        try:
            result = process_pdfs(request.FILES.getlist('files'), **form.cleaned_data)
        except DocumentProcessingError as error:
            form.add_error(None, str(error))
        else:
            if isinstance(result, dict):
                info = result
            else:
                content, filename, content_type = result
                response = FileResponse(content, as_attachment=True, filename=filename, content_type=content_type)
                response['Cache-Control'] = 'private, no-store'
                return response
    if request.headers.get('X-Studio-Download') == '1' and form.errors:
        message = ' '.join(error for errors in form.errors.values() for error in errors)
        return HttpResponse(message, status=400, content_type='text/plain; charset=utf-8')
    response = render(request, 'pdf-studio.html', {'form': form, 'info': info})
    response['Cache-Control'] = 'private, no-store'
    return response
