import pytest
from django.contrib.auth import authenticate
from django.urls import reverse

from users.models import CustomUser


@pytest.mark.django_db
def test_login_accepts_username_and_redirects(client, settings):
    settings.GOOGLE_ONLY_SIGN_IN = False
    CustomUser.objects.create_user(username='login-user', password='safe-test-password')

    response = client.post(
        reverse('login'),
        {'username': 'login-user', 'password': 'safe-test-password'},
    )

    assert response.status_code == 302
    assert response.url == reverse('dashboard')


@pytest.mark.django_db
def test_inactive_user_cannot_authenticate_by_email():
    user = CustomUser.objects.create_user(
        username='inactive-user',
        email='inactive@example.com',
        password='safe-test-password',
        is_active=False,
    )

    assert authenticate(username=user.email, password='safe-test-password') is None


@pytest.mark.django_db
def test_profile_requires_login(client):
    response = client.get(reverse('profile'))

    assert response.status_code == 302
    assert reverse('login') in response.url


@pytest.mark.django_db
def test_password_change_uses_django_validation_and_keeps_session(client, settings):
    settings.GOOGLE_ONLY_SIGN_IN = False
    user = CustomUser.objects.create_user(
        username='password-change-user', password='old-test-password-unique'
    )
    client.force_login(user)
    response = client.post(
        reverse('password_change'),
        {
            'old_password': 'old-test-password-unique',
            'new_password1': 'R8v#qLp3!MZ5x4aK',
            'new_password2': 'R8v#qLp3!MZ5x4aK',
        },
    )

    assert response.status_code == 302
    assert response.url == reverse('profile')
    user.refresh_from_db()
    assert user.check_password('R8v#qLp3!MZ5x4aK')
    assert client.get(reverse('profile')).status_code == 200


@pytest.mark.django_db
def test_logout_requires_post(client):
    user = CustomUser.objects.create_user(username='logout-user', password='safe-test-password')
    client.force_login(user)

    assert client.get(reverse('logout')).status_code == 405
    response = client.post(reverse('logout'))

    assert response.status_code == 302
    assert response.url == reverse('login')


@pytest.mark.django_db
def test_logout_accepts_same_origin_with_csrf_and_rejects_null_origin(django_user_model):
    from django.test import Client

    client = Client(enforce_csrf_checks=True)
    user = django_user_model.objects.create_user(username='logout-origin', email='logout-origin@example.test')
    client.force_login(user)
    assert client.get(reverse('profile')).status_code == 200
    csrf = client.cookies['csrftoken'].value
    assert client.post(reverse('logout'), {'csrfmiddlewaretoken': csrf}, HTTP_ORIGIN='null').status_code == 403
    assert client.session['_auth_user_id'] == str(user.pk)
    assert client.post(reverse('logout'), {'csrfmiddlewaretoken': csrf},
                       HTTP_ORIGIN='http://testserver').status_code == 302
    assert '_auth_user_id' not in client.session

@pytest.mark.django_db
def test_report_screenshot_requires_staff(client, monkeypatch):
    from io import BytesIO

    from django.core.files.storage import FileSystemStorage

    from users.models import ErrorReport

    report = ErrorReport.objects.create(
        name='Reporter', email='reporter@example.com', error_message='Sample report',
        screenshot='error_screenshots/sample.png',
    )
    monkeypatch.setattr(FileSystemStorage, '_open', lambda *args: BytesIO(b'sample'))
    url = reverse('report_screenshot', args=(report.pk,))
    assert client.get(url).status_code == 302
    assert client.get('/media/error_screenshots/sample.png').status_code == 404
    staff = CustomUser.objects.create_user(
        username='report-staff', email='staff@example.com', is_staff=True,
    )
    client.force_login(staff)
    response = client.get(url)
    assert response.status_code == 200
    assert response['Cache-Control'] == 'private, no-store'
    assert b''.join(response.streaming_content) == b'sample'
