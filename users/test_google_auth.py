import time
from urllib.parse import parse_qs, urlsplit

import pytest
from allauth.socialaccount.models import SocialAccount, SocialToken
from django.contrib.auth.models import Permission
from django.test import Client

from expense_tracker.models import Expense
from users.models import CustomUser

START = "/accounts/google/login/"
CALLBACK = START + "callback/"
PASSWORD = "Sample-passphrase-927!"


@pytest.fixture
def google(settings, monkeypatch):
    settings.GOOGLE_ONLY_SIGN_IN = False
    settings.GOOGLE_OAUTH_ENABLED = True
    settings.SOCIALACCOUNT_PROVIDERS = {"google": {
        "SCOPE": ["openid", "email", "profile"], "OAUTH_PKCE_ENABLED": True,
        "APP": {"client_id": "fixture-client", "secret": "fixture-only"},
    }}
    monkeypatch.setattr(
        "users.google_auth.VerifiedGoogleOAuth2Adapter.get_access_token_data",
        lambda *args, **kwargs: {"access_token": "mock-access", "id_token": "mock-id"},
    )
    claims = {"sub": "google-subject-123", "email": "member@example.test", "email_verified": True,
              "given_name": "Member", "exp": time.time() + 300}

    def decode(app, token, verify_signature):
        assert app.client_id == "fixture-client"
        assert token == "mock-id" and verify_signature
        return claims

    monkeypatch.setattr("users.google_auth._verify_and_decode", decode)
    return claims


def start(client, google, **kwargs):
    response = client.post(START, kwargs)
    assert response.status_code == 302
    target = urlsplit(response.url)
    assert target.hostname == "accounts.google.com", response.url
    query = parse_qs(target.query)
    assert query["code_challenge_method"] == ["S256"]
    assert set(query["scope"][0].split()) == {"openid", "email", "profile"}
    assert query["redirect_uri"][0].endswith(CALLBACK)
    google["nonce"] = query["nonce"][0]
    return query["state"][0]


def finish(client, state, **kwargs):
    return client.get(CALLBACK, {"state": state, "code": "fixture-code", **kwargs})


@pytest.mark.django_db
def test_registration_returning_uid_and_password_set(client, google):
    first = finish(client, start(client, google, next="https://elsewhere.example/"))
    assert first.url == "/dashboard/"
    user = CustomUser.objects.get(email="member@example.test")
    assert not user.has_usable_password() and not user.is_staff and not user.is_superuser
    assert SocialAccount.objects.get().uid == google["sub"]
    assert not SocialToken.objects.exists()
    assert client.post("/profile/google/disconnect/", {"password": PASSWORD}).url == "/profile/"
    assert SocialAccount.objects.count() == 1
    response = client.post("/password-change/", {"new_password1": PASSWORD, "new_password2": PASSWORD})
    assert response.url == "/profile/"
    user.refresh_from_db()
    assert user.check_password(PASSWORD)
    client.post("/logout/")
    google["email"] = "changed@example.test"
    assert finish(client, start(client, google)).url == "/dashboard/"
    assert client.session["_auth_user_id"] == str(user.pk)
    assert CustomUser.objects.filter(email__in=["member@example.test", "changed@example.test"]).count() == 1
    client.post("/profile/google/disconnect/", {"password": PASSWORD})
    assert not SocialAccount.objects.exists()
    client.post("/logout/")
    assert client.post("/login/", {"username": user.username, "password": PASSWORD}).status_code == 302


@pytest.mark.django_db
def test_existing_email_requires_password_and_preserves_records(client, google):
    user = CustomUser.objects.create_user("original-name", "Member@example.test", PASSWORD, is_staff=True)
    permission = Permission.objects.get(codename="view_expense")
    user.user_permissions.add(permission)
    entry = Expense.objects.create(user=user, amount=20, date="2025-01-10", category="Food")
    assert finish(client, start(client, google)).url == "/login/"
    assert "_auth_user_id" not in client.session
    assert not SocialAccount.objects.exists()
    assert client.post("/login/", {"username": user.email, "password": PASSWORD}).status_code == 302
    assert client.post(START, {"intent": "connect", "password": "incorrect"}).url == "/profile/"
    assert finish(client, start(client, google, intent="connect", password=PASSWORD)).url == "/profile/"
    assert SocialAccount.objects.get().user_id == user.pk
    client.post("/logout/")
    assert finish(client, start(client, google)).url == "/dashboard/"
    assert client.session["_auth_user_id"] == str(user.pk)
    assert client.get("/expenses/?month=2025-01").status_code == 200
    assert Expense.objects.get(pk=entry.pk).user_id == user.pk
    user.refresh_from_db()
    assert user.is_staff and user.username == "original-name" and user.check_password(PASSWORD)
    assert user.user_permissions.filter(pk=permission.pk).exists()
    user.is_active = False
    user.save(update_fields=["is_active"])
    client.post("/logout/")
    assert finish(client, start(client, google)).url == "/login/"
    assert client.post("/login/", {"username": user.username, "password": PASSWORD}).status_code == 400


@pytest.mark.django_db
def test_cancellation_state_and_unverified_google_deny_authentication(client, google):
    state = start(client, google)
    assert finish(Client(), state).url == "/login/"
    assert finish(client, state, error="access_denied").url == "/login/"
    assert finish(client, state).url == "/login/"
    state = start(client, google)
    google["email_verified"] = False
    assert finish(client, state).url == "/login/"
    google["email_verified"] = True
    state = start(client, google)
    google["nonce"] = "different"
    assert finish(client, state).url == "/login/"
    assert not SocialAccount.objects.exists()


def test_feature_disabled(client, settings):
    settings.GOOGLE_OAUTH_ENABLED = False
    assert b"Continue with Google" not in client.get("/login/").content
    assert client.post(START).status_code == 404
    assert client.get(CALLBACK).status_code == 404


@pytest.mark.django_db
def test_google_only_disables_password_entry_points(client, google, settings):
    settings.GOOGLE_ONLY_SIGN_IN = True
    user = CustomUser.objects.create_user("password-only", "legacy@example.test", PASSWORD)
    assert b'name="password"' not in client.get("/login/").content
    assert client.post("/login/", {"username": user.username, "password": PASSWORD}).status_code == 405
    assert client.get("/admin/login/").url == "/login/"
    assert finish(client, start(client, google)).url == "/dashboard/"


def test_form_requires_post_and_csrf(google):
    client = Client(enforce_csrf_checks=True)
    assert client.get(START).status_code == 405
    assert client.post(START).status_code == 403
    assert b"Continue with Google" in client.get("/login/").content
    assert b"Continue with Google" in client.get("/register/").content


@pytest.mark.django_db
def test_conflicting_registration_rolls_back_new_user(client, google, monkeypatch):
    from allauth.socialaccount.models import SocialLogin

    original = CustomUser.objects.create_user("original", "original@example.test", PASSWORD)
    SocialAccount.objects.create(provider="google", uid=google["sub"], user=original)
    # The second request performed lookup before the first committed this subject.
    monkeypatch.setattr(SocialLogin, "lookup", lambda self: None)
    assert finish(client, start(client, google)).url == "/login/"
    assert SocialAccount.objects.get().user_id == original.pk
    assert not CustomUser.objects.filter(email=google["email"]).exists()
    assert "_auth_user_id" not in client.session


def test_missing_credentials_disable_google(monkeypatch):
    import os
    import subprocess
    import sys

    env = {**os.environ, "GOOGLE_OAUTH_ENABLED": "True", "GOOGLE_CLIENT_ID": "fixture-client",
           "GOOGLE_CLIENT_SECRET": "", "DJANGO_SETTINGS_MODULE": "utility.test_settings"}
    subprocess.run([sys.executable, "-c",
                    "from django.conf import settings; assert not settings.GOOGLE_OAUTH_ENABLED"],
                   env=env, check=True, capture_output=True)
