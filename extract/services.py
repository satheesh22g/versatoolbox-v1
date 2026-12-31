"""Bounded document processing for text extraction."""

from contextlib import contextmanager
from threading import RLock
from typing import BinaryIO

from django.conf import settings


# PyMuPDF cannot safely run on multiple threads within the same process.
PDF_PROCESS_LOCK = RLock()


class DocumentProcessingError(ValueError):
    """Raised when an uploaded document is invalid or exceeds configured limits."""


@contextmanager
def open_uploaded_pdf(uploaded_file):
    import pymupdf as fitz

    if uploaded_file.size > settings.MAX_UPLOAD_SIZE:
        raise DocumentProcessingError('The uploaded file is too large.')
    try:
        uploaded_file.seek(0)
        if b'%PDF-' not in uploaded_file.read(1024):
            raise DocumentProcessingError('Upload a valid PDF file.')
        if hasattr(uploaded_file, 'temporary_file_path'):
            source = {'filename': uploaded_file.temporary_file_path()}
        else:
            uploaded_file.seek(0)
            data = uploaded_file.read(settings.MAX_UPLOAD_SIZE + 1)
            if len(data) > settings.MAX_UPLOAD_SIZE:
                raise DocumentProcessingError('The uploaded file is too large.')
            source = {'stream': data}
        with PDF_PROCESS_LOCK, fitz.open(filetype='pdf', **source) as document:
            if document.needs_pass:
                raise DocumentProcessingError('Encrypted PDFs are not supported.')
            if not 1 <= document.page_count <= settings.MAX_DOCUMENT_PAGES:
                raise DocumentProcessingError('The PDF is empty or has too many pages.')
            yield document
    except DocumentProcessingError:
        raise
    except (fitz.FileDataError, RuntimeError, OSError) as error:
        raise DocumentProcessingError('The uploaded PDF could not be read.') from error
    finally:
        uploaded_file.seek(0)


def extract_pdf_text(uploaded_file: BinaryIO) -> str:
    with open_uploaded_pdf(uploaded_file) as document:
        parts: list[str] = []
        total_characters = 0
        for page in document:
            text = page.get_text('text') or ''
            total_characters += len(text)
            if total_characters > 2_000_000:
                raise DocumentProcessingError('The extracted text exceeds the processing limit.')
            parts.append(text)
        return ' '.join(parts).replace('\n', ' ').strip()
