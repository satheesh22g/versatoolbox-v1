from django.contrib.admin.views.decorators import staff_member_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST

from api.models import ContactMessage


@staff_member_required
@ensure_csrf_cookie
def display_contact_messages(request):
    messages = ContactMessage.objects.order_by('-sent_at', '-pk')
    return render(request, 'messages.html', {'messages': messages})


@staff_member_required
@require_POST
def mark_as_read(request, message_id):
    message = get_object_or_404(ContactMessage, pk=message_id)
    if not message.read:
        message.read = True
        message.save(update_fields=('read',))
    return JsonResponse({'status': 'success'})
