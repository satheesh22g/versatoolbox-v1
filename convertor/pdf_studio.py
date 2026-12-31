"""Bounded PDF operations used by Document Studio."""
from contextlib import ExitStack
from tempfile import SpooledTemporaryFile, TemporaryDirectory
from pathlib import Path
from zipfile import ZipFile

from django.conf import settings
from django.core.files import File

from extract.services import DocumentProcessingError, open_uploaded_pdf
from utility.temp_files import work_directory


def page_selection(value, total):
    if not value.strip():
        return list(range(total))
    result = []
    for part in value.split(','):
        bounds = part.strip().split('-')
        try:
            if len(bounds) not in (1, 2):
                raise ValueError
            start, end = int(bounds[0]), int(bounds[-1])
            if not 1 <= start <= end <= total or len(result) + end - start + 1 > settings.MAX_DOCUMENT_PAGES:
                raise ValueError
        except ValueError as error:
            raise DocumentProcessingError('Enter page numbers or ranges within the document, such as 3,1-2.') from error
        result.extend(range(start - 1, end))
    return result


def _output(write):
    buffer = SpooledTemporaryFile(max_size=1024 * 1024, dir=work_directory())
    try:
        write(buffer)
        if buffer.tell() > settings.MAX_CONVERSION_OUTPUT_SIZE:
            raise DocumentProcessingError('The generated file exceeds the output size limit.')
        buffer.seek(0)
        return buffer
    except BaseException:
        buffer.close()
        raise


class TemporaryPDF(File):
    def __init__(self, file, directory):
        super().__init__(file)
        self.directory = directory

    def close(self):
        try:
            super().close()
        finally:
            self.directory.cleanup()


def _save_pdf(document, **options):
    directory = TemporaryDirectory(prefix='versa-pdf-', dir=work_directory())
    try:
        path = Path(directory.name) / 'output.pdf'
        document.save(path, **options)
        if path.stat().st_size > settings.MAX_CONVERSION_OUTPUT_SIZE:
            raise DocumentProcessingError('The generated file exceeds the output size limit.')
        return TemporaryPDF(path.open('rb'), directory)
    except BaseException:
        directory.cleanup()
        raise


def process_pdfs(files, operation, selection='', angle=0):
    import pymupdf as fitz

    if operation not in {'merge', 'split', 'select', 'rotate', 'compress', 'inspect'}:
        raise DocumentProcessingError('Choose a PDF operation.')
    if not files or len(files) > (10 if operation == 'merge' else 1):
        raise DocumentProcessingError('Choose one PDF, or up to ten for merging.')
    if sum(file.size for file in files) > settings.MAX_UPLOAD_SIZE:
        raise DocumentProcessingError('The combined upload exceeds the size limit.')

    with ExitStack() as stack:
        documents = [stack.enter_context(open_uploaded_pdf(upload)) for upload in files]
        source = documents[0]
        if sum(len(document) for document in documents) > settings.MAX_DOCUMENT_PAGES:
            raise DocumentProcessingError('The combined documents exceed the page limit.')
        if operation == 'inspect':
            return {'pages': len(source), 'size': files[0].size, 'metadata': source.metadata}
        if operation == 'compress':
            return _save_pdf(source, garbage=4, deflate=True), 'optimized.pdf', 'application/pdf'
        pages = page_selection(selection, len(source)) if operation in {'split', 'select', 'rotate'} else []
        if operation == 'split':
            def split(buffer):
                with ZipFile(buffer, 'w') as archive:
                    for index, page in enumerate(pages, 1):
                        with fitz.open() as output:
                            output.insert_pdf(source, from_page=page, to_page=page)
                            data = output.tobytes(deflate=True)
                            if buffer.tell() + len(data) > settings.MAX_CONVERSION_OUTPUT_SIZE:
                                raise DocumentProcessingError('The generated archive exceeds the output size limit.')
                            archive.writestr(f'page-{index:03d}.pdf', data)
            return _output(split), 'pdf-pages.zip', 'application/zip'
        with fitz.open() as output:
            if operation == 'merge':
                for document in documents:
                    output.insert_pdf(document)
            elif operation == 'select':
                for page in pages:
                    output.insert_pdf(source, from_page=page, to_page=page)
            elif operation == 'rotate':
                if angle not in (90, 180, 270):
                    raise DocumentProcessingError('Choose 90, 180, or 270 degrees.')
                output.insert_pdf(source)
                for index in set(pages):
                    page = output[index]
                    page.set_rotation(page.rotation + angle)
            return _save_pdf(output, garbage=3, deflate=True), 'document.pdf', 'application/pdf'
