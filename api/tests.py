import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from api.models import ContactMessage
from users.models import CustomUser


@pytest.mark.django_db
def test_contact_api_allows_public_submission_but_not_listing():
    client = APIClient()
    payload = {
        'name': 'Visitor',
        'email': 'visitor@example.com',
        'subject': 'Question',
        'message': 'Please contact me.',
    }

    created = client.post(reverse('contactmessage-list'), payload, format='json')

    assert created.status_code == 201
    assert created.data['read'] is False
    assert client.get(reverse('contactmessage-list')).status_code == 403


@pytest.mark.django_db
def test_contact_api_management_requires_staff():
    message = ContactMessage.objects.create(
        name='Visitor',
        email='visitor@example.com',
        subject='Question',
        message='Please contact me.',
    )
    staff = CustomUser.objects.create_user(
        username='staff-user', password='safe-test-password', is_staff=True
    )
    client = APIClient()
    message_url = reverse('contactmessage-detail', args=(message.pk,))
    assert client.patch(message_url, {'subject': 'Changed'}, format='json').status_code == 403

    client.force_authenticate(staff)
    updated = client.patch(message_url, {'subject': 'Changed'}, format='json')

    assert updated.status_code == 200
    message.refresh_from_db()
    assert message.subject == 'Changed'


@pytest.mark.django_db
def test_mark_as_read_persists_and_rejects_get(client):
    message = ContactMessage.objects.create(
        name='Visitor',
        email='visitor@example.com',
        subject='Question',
        message='Please contact me.',
    )
    staff = CustomUser.objects.create_user(
        username='message-staff', password='safe-test-password', is_staff=True
    )
    client.force_login(staff)
    url = reverse('mark_as_read', args=(message.pk,))

    assert client.get(url).status_code == 405
    response = client.post(url)

    assert response.status_code == 200
    message.refresh_from_db()
    assert message.read is True
