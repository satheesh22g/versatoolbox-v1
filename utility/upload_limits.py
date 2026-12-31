from django.conf import settings
from django.http import HttpResponse


class MultipartSizeLimit:
    """Reject oversized multipart bodies before Django parses or spools them."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method == 'POST' and request.content_type == 'multipart/form-data':
            length = request.META.get('CONTENT_LENGTH', '')
            if length:
                try:
                    oversized = int(length) > settings.MAX_UPLOAD_SIZE + 128 * 1024
                except (TypeError, ValueError):
                    return HttpResponse('Invalid upload length.', status=400, headers={'Cache-Control': 'no-store'})
                if oversized:
                    return HttpResponse('The upload exceeds the size limit.', status=413, headers={'Cache-Control': 'no-store'})
        return self.get_response(request)
