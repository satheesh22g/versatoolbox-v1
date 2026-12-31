from rest_framework import permissions, throttling, viewsets
from .models import ContactMessage
from .serializers import ContactMessageSerializer

class ContactSubmissionThrottle(throttling.SimpleRateThrottle):
    rate = '10/min'

    def get_cache_key(self, request, view):
        # Do not trust client-supplied forwarded IP headers.
        address = request.META.get('REMOTE_ADDR') or 'unknown'
        identity = f'user:{request.user.pk}' if request.user.is_authenticated else address
        return f'contact_submission:{identity}'


class ContactMessageViewSet(viewsets.ModelViewSet):
    queryset = ContactMessage.objects.all().order_by('-sent_at', '-pk')
    serializer_class = ContactMessageSerializer

    def get_permissions(self):
        permission_class = (
            permissions.AllowAny if self.action == 'create' else permissions.IsAdminUser
        )
        return [permission_class()]

    def get_throttles(self):
        return [ContactSubmissionThrottle()] if self.action == 'create' else super().get_throttles()
