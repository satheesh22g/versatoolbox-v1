from django.http import HttpResponse
from django.views.decorators.http import require_safe


@require_safe
def health(request):
    """Check WSGI liveness without waking the database or calling integrations."""
    request.get_host()
    return HttpResponse('ok\n', content_type='text/plain; charset=utf-8',
                        headers={'Cache-Control': 'no-store'})
