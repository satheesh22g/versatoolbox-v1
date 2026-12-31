from datetime import datetime, timezone

from django.http import FileResponse, HttpResponse, HttpResponseNotFound
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from .services import DocumentProcessingError, extract_pdf_text
from utility.temp_files import access_pdf, store_pdf


@require_http_methods(['GET', 'POST'])
def pdf_extraction(request):
    if request.method == 'GET':
        return render(request, 'pdf_extraction.html')

    uploads = request.FILES.getlist('document')
    try:
        if len(uploads) != 1:
            raise DocumentProcessingError('Choose one PDF.')
        upload = uploads[0]
        text = extract_pdf_text(upload)
    except DocumentProcessingError as error:
        return render(request, 'pdf_extraction.html', {'message': str(error)}, status=400)

    try:
        identifier, metadata = store_pdf(request, upload)
    except OSError:
        return render(request, 'pdf_extraction.html',
                      {'message': 'Temporary storage is busy. Try again shortly.'}, status=503)
    return render(request, 'result.html', {
        'extracted_text': text, 'result_id': identifier, 'result_size': metadata['size'],
        'expires_at': datetime.fromtimestamp(metadata['expires'], timezone.utc),
    })


@require_http_methods(['GET', 'POST'])
def extraction_download(request, identifier):
    status, file = access_pdf(request, identifier, clear=request.method == 'POST')
    if status == 204:
        return redirect('pdf_extraction')
    if status == 410:
        return render(request, 'pdf_extraction.html',
                      {'message': 'This result has expired. Please upload your file again.'}, status=410)
    if status == 409:
        return HttpResponse('A download is in progress. Try again shortly.', status=409)
    if status == 404:
        return HttpResponseNotFound()
    return FileResponse(file, as_attachment=True, filename='document.pdf', content_type='application/pdf')


def private_document(request, path):
    return HttpResponseNotFound()
