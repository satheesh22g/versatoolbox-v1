"""Google OAuth and explicit binding to the existing Django user."""
import secrets
import time

from allauth.account.authentication import get_authentication_records
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter, get_adapter
from allauth.socialaccount.models import SocialAccount
from allauth.socialaccount.providers.base import AuthError, AuthProcess
from allauth.socialaccount.providers.google.views import GoogleOAuth2Adapter, _verify_and_decode
from allauth.socialaccount.providers.oauth2.client import OAuth2Error
from allauth.socialaccount.providers.oauth2.views import OAuth2CallbackView
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, OperationalError, transaction
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.crypto import constant_time_compare
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from .models import CustomUser


def google_context(request):
    return {"google_oauth_enabled": settings.GOOGLE_OAUTH_ENABLED,
            "google_only_sign_in": settings.GOOGLE_ONLY_SIGN_IN}


def _enabled():
    if not settings.GOOGLE_OAUTH_ENABLED:
        raise Http404


def _notice(request, message, *, success=False):
    (messages.success if success else messages.error)(request, message)
    return redirect("profile" if request.user.is_authenticated else "login")


def _stop(request, message):
    raise ImmediateHttpResponse(_notice(request, message))


def _recent(start):
    return isinstance(start, (float, int)) and 0 <= time.time() - start <= 300


def google_recent(request):
    return request.user.is_authenticated and any(
        entry.get("method") == "socialaccount" and entry.get("provider") == "google"
        and _recent(entry.get("at"))
        for entry in get_authentication_records(request, request.user)
    )


@require_GET
def google_register(request):
    _enabled()
    if request.user.is_authenticated:
        return redirect("dashboard")
    return render(request, "google_register.html")


@require_POST
@never_cache
def google_start(request):
    _enabled()
    connecting = request.POST.get("intent") == "connect"
    binding = {}
    if request.user.is_authenticated:
        if not connecting:
            return redirect("profile")
        if not request.user.is_active or not request.user.check_password(request.POST.get("password", "")):
            return _notice(request, "Enter your current VersaToolbox password to connect Google.")
        binding = {"user": str(request.user.pk), "confirmed": time.time()}
    elif connecting:
        return redirect("login")
    nonce = secrets.token_urlsafe(32)
    provider = get_adapter(request).get_provider(request, "google")
    return provider.redirect(
        request, process=AuthProcess.CONNECT if binding else AuthProcess.LOGIN,
        next_url=reverse("profile" if binding else "dashboard"),
        data={"nonce": nonce, **binding}, auth_params={"nonce": nonce, "prompt": "select_account"},
    )


class VerifiedGoogleOAuth2Adapter(GoogleOAuth2Adapter):
    def parse_token(self, data):
        try:
            return super().parse_token(data)
        except (KeyError, TypeError, ValueError):
            raise OAuth2Error("Invalid Google token response") from None

    def complete_login(self, request, app, token, **kwargs):
        credential = kwargs["response"].get("id_token")
        if not credential:
            raise OAuth2Error("Missing Google identity token")
        claims = _verify_and_decode(app, credential, verify_signature=True)
        nonce, subject, expiration = (claims.get(key) for key in ("nonce", "sub", "exp"))
        if (not isinstance(nonce, str) or not constant_time_compare(nonce, request.google_oauth_nonce)
                or not isinstance(subject, str) or not 0 < len(subject) <= 191
                or not isinstance(expiration, (int, float)) or not expiration > time.time()):
            raise OAuth2Error("Invalid Google identity token")
        if claims.get("email_verified") is not True or not isinstance(claims.get("email"), str):
            _stop(request, "Google must verify your email address before you can continue.")
        email = claims["email"].strip().lower()
        try:
            validate_email(email)
        except ValidationError:
            raise OAuth2Error("Invalid Google email address") from None
        if len(email) > CustomUser._meta.get_field("email").max_length:
            raise OAuth2Error("Invalid Google email address")
        login = self.get_provider().sociallogin_from_response(request, {**claims, "email": email})
        login.account.extra_data = {"email": email}
        return login


class BoundGoogleCallback(OAuth2CallbackView):
    def _get_state(self, request, provider):
        state, response = super()._get_state(request, provider)
        if response is not None:
            return state, response
        nonce = (state.get("data") or {}).get("nonce")
        if not isinstance(nonce, str) or not state.get("pkce_code_verifier"):
            return None, _notice(request, "Google sign-in expired. Please try again.")
        request.google_oauth_nonce = nonce
        return state, None


_callback = BoundGoogleCallback.adapter_view(VerifiedGoogleOAuth2Adapter)


@require_GET
@never_cache
def google_callback(request):
    _enabled()
    try:
        response = _callback(request)
    except (IntegrityError, OperationalError):
        response = _notice(request, "Your account could not be updated. Please try again.")
    response["Referrer-Policy"] = "no-referrer"
    return response


class GoogleIdentityAdapter(DefaultSocialAccountAdapter):
    def on_authentication_error(self, request, provider, error=None, **kwargs):
        _stop(request, "Google sign-in was cancelled." if error == AuthError.CANCELLED else
              "Google sign-in could not be completed. Please try again.")

    def pre_social_login(self, request, sociallogin):
        _enabled()
        email = sociallogin.email_addresses[0].email
        if sociallogin.state.get("process") == AuthProcess.CONNECT:
            self._connect(request, sociallogin, email)
        if request.user.is_authenticated or (sociallogin.is_existing and not sociallogin.user.is_active):
            _stop(request, "Google sign-in is unavailable for this account.")
        if not sociallogin.is_existing and CustomUser.objects.filter(email__iexact=email).exists():
            _stop(request, "Sign in with your existing password, then connect Google from your profile.")

    def _connect(self, request, sociallogin, email):
        proof = sociallogin.state.get("data") or {}
        if (not request.user.is_authenticated or proof.get("user") != str(request.user.pk)
                or not _recent(proof.get("confirmed"))):
            _stop(request, "Confirm your current password again to connect Google.")
        with transaction.atomic():
            owner = CustomUser.objects.select_for_update().get(pk=request.user.pk)
            if not owner.is_active or not owner.has_usable_password() or owner.email.lower() != email:
                _stop(request, "Use the verified Google address that matches your VersaToolbox account.")
            links = SocialAccount.objects.filter(provider="google")
            if links.filter(uid=sociallogin.account.uid).exclude(user=owner).exists():
                _stop(request, "This Google account is already connected to another account.")
            if links.filter(user=owner).exclude(uid=sociallogin.account.uid).exists():
                _stop(request, "Disconnect the current Google account before connecting another one.")
            link, _ = links.get_or_create(uid=sociallogin.account.uid, defaults={
                "user": owner, "provider": "google", "extra_data": {"email": email},
            })
            if link.user_id != owner.pk:
                _stop(request, "This Google account is already connected to another account.")
        raise ImmediateHttpResponse(_notice(request, "Google is connected.", success=True))

    @transaction.atomic
    def save_user(self, request, sociallogin, form=None):
        sociallogin.user.is_staff = False
        sociallogin.user.is_superuser = False
        return super().save_user(request, sociallogin, form)


@login_required
@require_POST
def google_disconnect(request):
    _enabled()
    if settings.GOOGLE_ONLY_SIGN_IN:
        return _notice(request, "Google must stay connected because it is the sign-in method.")
    with transaction.atomic():
        owner = CustomUser.objects.select_for_update().get(pk=request.user.pk)
        if not owner.is_active or not owner.has_usable_password():
            return _notice(request, "Set a password before disconnecting Google.")
        if not owner.check_password(request.POST.get("password", "")):
            return _notice(request, "Enter your current VersaToolbox password to disconnect Google.")
        SocialAccount.objects.filter(user=owner, provider="google").delete()
    return _notice(request, "Google is disconnected.", success=True)
