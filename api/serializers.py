from rest_framework import serializers
from .models import ContactMessage

class ContactMessageSerializer(serializers.ModelSerializer):
    sent_at = serializers.DateTimeField(read_only=True)
    read = serializers.BooleanField(read_only=True)

    class Meta:
        model = ContactMessage
        fields = ('id', 'name', 'email', 'subject', 'message', 'sent_at', 'read')
        read_only_fields = ('id', 'sent_at', 'read')
