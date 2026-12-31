"""Google Places discovery, with persistent quota counters and no response cache."""
import json
import re
from datetime import UTC, timedelta
from secrets import token_hex
from urllib.parse import urlsplit
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from django.conf import settings
from django.core import signing
from django.db import OperationalError, transaction
from django.db.models import F
from django.utils import timezone
from django.utils.crypto import salted_hmac

from .models import PlacesLease, PlacesUsage

BASE = 'https://places.googleapis.com/v1/places'
FIELDS = ('id', 'displayName', 'formattedAddress', 'primaryType', 'attributions')
PLACE_ID = re.compile(r'[A-Za-z0-9_-]{1,255}')
MAX_RESPONSE = 256 * 1024
SIGNING_SALT = 'food.google-place.selection'


class PlacesUnavailable(Exception):
    pass


def enabled():
    return bool(settings.GOOGLE_PLACES_ENABLED and settings.GOOGLE_PLACES_API_KEY)


def selection(place_id):
    return signing.dumps(place_id, salt=SIGNING_SALT)


def selected_id(token):
    if len(token) > 600:
        raise signing.BadSignature
    value = signing.loads(token, salt=SIGNING_SALT, max_age=1800)
    if not isinstance(value, str) or not PLACE_ID.fullmatch(value):
        raise signing.BadSignature
    return value


def _digest(value):
    return salted_hmac('food-places-quota', value, algorithm='sha256').hexdigest()


def _owner(request):
    if request.user.is_authenticated:
        return f'user:{request.user.pk}'
    if 'food_places_session' not in request.session:
        request.session['food_places_session'] = token_hex(16)
    return f'session:{request.session["food_places_session"]}'


def _reserve(fingerprint, owner):
    now = timezone.now()
    day = now.astimezone(UTC).date()
    expiry = now + timedelta(seconds=30)
    limit = settings.GOOGLE_PLACES_DAILY_LIMIT
    try:
        with transaction.atomic():
            PlacesLease.objects.filter(expires_at__lte=now).delete()
            _, acquired = PlacesLease.objects.get_or_create(
                fingerprint=fingerprint, defaults={'expires_at': expiry},
            )
            if not acquired:
                raise PlacesUnavailable('An identical search is already running. Try again shortly.')
            PlacesUsage.objects.filter(day__lt=day - timedelta(days=2)).delete()
            for bucket, cap in (('places', limit), (_digest(owner), min(limit, 12))):
                counter, _ = PlacesUsage.objects.get_or_create(day=day, bucket=bucket)
                if not PlacesUsage.objects.filter(pk=counter.pk, count__lt=cap).update(count=F('count') + 1):
                    raise PlacesUnavailable('Google Places has reached its search limit. Try again later.')
    except OperationalError:
        raise PlacesUnavailable('Google Places is busy. Try again shortly.') from None
    return expiry


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_opener = build_opener(_NoRedirect)


def _transport(method, url, headers, payload):
    # urllib's HTTPS handler verifies certificates and hostnames using OS trust.
    body = json.dumps(payload).encode() if payload is not None else None
    request = Request(url, data=body, headers={**headers, 'Content-Type': 'application/json'}, method=method)
    try:
        with _opener.open(request, timeout=5) as response:
            data = response.read(MAX_RESPONSE + 1)
    except HTTPError as error:
        status = error.code
        error.close()
        if status == 429:
            raise PlacesUnavailable('Google Places has reached its search limit. Try again later.') from None
        raise PlacesUnavailable('Google Places is unavailable right now.') from None
    if len(data) > MAX_RESPONSE:
        raise PlacesUnavailable('Google Places returned an unexpected response.')
    return json.loads(data)


def _fetch(request, suffix, payload=None):
    if not enabled():
        raise PlacesUnavailable('Google Places is not configured.')
    fingerprint = _digest(json.dumps((suffix, payload), sort_keys=True))
    expiry = _reserve(fingerprint, _owner(request))
    fields = FIELDS if payload is None else tuple(f'places.{field}' for field in FIELDS)
    try:
        data = _transport('GET' if payload is None else 'POST', BASE + suffix, {
            'X-Goog-Api-Key': settings.GOOGLE_PLACES_API_KEY,
            'X-Goog-FieldMask': ','.join(fields),
        }, payload)
        if not isinstance(data, dict):
            raise PlacesUnavailable('Google Places returned an unexpected response.')
        return data
    except (URLError, TimeoutError, ValueError):
        raise PlacesUnavailable('Google Places is unavailable right now.') from None
    finally:
        # If a database lock prevents release, the persisted lease expires on its own.
        try:
            PlacesLease.objects.filter(fingerprint=fingerprint, expires_at=expiry).delete()
        except OperationalError:
            pass


def _place(data):
    if not isinstance(data, dict):
        return None
    uid = data.get('id')
    display_name = data.get('displayName')
    name = display_name.get('text') if isinstance(display_name, dict) else None
    if not isinstance(uid, str) or not PLACE_ID.fullmatch(uid) or not isinstance(name, str) or not name.strip():
        return None
    address = data.get('formattedAddress')
    attributions = []
    provider_credits = data.get('attributions')
    for attribution in provider_credits if isinstance(provider_credits, list) else ():
        if isinstance(attribution, dict) and isinstance(attribution.get('provider'), str):
            uri = attribution.get('providerUri')
            try:
                parsed = urlsplit(uri) if isinstance(uri, str) else None
            except ValueError:
                parsed = None
            attributions.append((attribution['provider'], uri if parsed and parsed.scheme == 'https'
                                 and parsed.hostname and not parsed.username else ''))
    return {'id': uid, 'name': name[:120], 'address': address[:240] if isinstance(address, str) else '',
            'category': 'cafe' if data.get('primaryType') in ('cafe', 'coffee_shop') else 'restaurant',
            'attributions': attributions}


def search(request, latitude, longitude, radius, query, city):
    circle = None if latitude is None or longitude is None else {
        'center': {'latitude': round(latitude, 3), 'longitude': round(longitude, 3)}, 'radius': radius * 1000}
    if query or circle is None:
        payload = {'textQuery': f'{query} restaurants or cafés near {city}'.strip(), 'pageSize': 12}
        if circle is not None:
            payload['locationBias'] = {'circle': circle}
        data = _fetch(request, ':searchText', payload)
    else:
        data = _fetch(request, ':searchNearby', {
            'includedTypes': ['restaurant', 'cafe'], 'maxResultCount': 12,
            'locationRestriction': {'circle': circle},
        })
    places = data.get('places', [])
    if not isinstance(places, list):
        raise PlacesUnavailable('Google Places returned an unexpected response.')
    return list({item['id']: item for raw in places[:12] if (item := _place(raw))}.values())


def details(request, place_id):
    if not PLACE_ID.fullmatch(place_id):
        raise PlacesUnavailable('This Google Maps listing is unavailable.')
    result = _place(_fetch(request, '/' + place_id))
    if result is None or result['id'] != place_id:
        raise PlacesUnavailable('This Google Maps listing is unavailable.')
    return result
