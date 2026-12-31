from decimal import Decimal
from io import BytesIO
from urllib.error import HTTPError

import pytest
from django.urls import reverse

from . import google_places
from .models import PlacesLease, PlacesUsage, Rating, Restaurant, Saved
from trips.models import Activity, Trip
from trips.views import enrich


@pytest.mark.parametrize(('status', 'notice'), [
    (400, 'unavailable'), (403, 'unavailable'), (429, 'search limit'), (503, 'unavailable'),
])
def test_https_transport_handles_provider_errors_without_exposing_payload(monkeypatch, status, notice):
    def rejected(request, timeout):
        assert request.full_url.startswith('https://places.googleapis.com/')
        raise HTTPError(request.full_url, status, 'test', {}, BytesIO(b'private response'))

    monkeypatch.setattr(google_places._opener, 'open', rejected)
    with pytest.raises(google_places.PlacesUnavailable, match=notice):
        google_places._transport('POST', google_places.BASE + ':searchNearby', {}, {})


@pytest.mark.django_db
def test_empty_provider_response_preserves_fallback(client, places, monkeypatch):
    monkeypatch.setattr(google_places, '_transport', lambda *args: {})
    Restaurant.objects.create(source='osm', external_id='node/504', name='OSM empty-response fallback',
                              category='cafe', status='active', latitude='14.682', longitude='77.601')
    response = client.get('/food/?city=Anantapur')
    assert not response.context['places']
    assert 'No Google Maps listings' in response.context['places_notice']
    assert b'OSM empty-response fallback' in response.content


@pytest.fixture
def places(settings, monkeypatch):
    settings.GOOGLE_PLACES_ENABLED = True
    settings.GOOGLE_PLACES_API_KEY = 'mock-places-key'
    settings.GOOGLE_PLACES_DAILY_LIMIT = 80
    calls = []
    record = {
        'id': 'mock-cafe-01', 'displayName': {'text': 'Test Kitchen Café'},
        'formattedAddress': 'Demo Market Road', 'primaryType': 'cafe',
        'rating': 4.8, 'userRatingCount': 800,
    }

    def transport(method, url, headers, payload):
        calls.append((method, url, headers, payload))
        return {'places': [record, record]} if method == 'POST' else record

    monkeypatch.setattr(google_places, '_transport', transport)
    return calls


@pytest.mark.django_db
def test_nearby_search_details_and_rating_preserve_provenance(client, places, django_user_model):
    osm = Restaurant.objects.create(source='osm', external_id='node/101', name='Test Kitchen Café',
                                    category='cafe', status='active', latitude='14.682', longitude='77.601')
    owner = django_user_model.objects.create_user('reviewer', email='reviewer@example.test')
    client.force_login(owner)
    assert client.get('/food/').status_code == 200
    assert not places
    response = client.get('/food/?city=Anantapur')
    assert response.status_code == 200
    assert 'Test Kitchen Café' in response.content.decode()
    assert b'Demo Market Road' in response.content
    assert b'Google Maps</span>' in response.content
    assert b'Not yet rated' not in response.content
    assert 'aria-label="Score unavailable">—' in response.content.decode()
    assert response.content.count(b'class="food-bar-track"') == 6
    assert b'Spending estimate unavailable' not in response.content
    assert len(response.context['places']) == 1
    assert response['Cache-Control'] == 'private, no-store'
    assert places[0][1].endswith(':searchNearby')
    mask = places[0][2]['X-Goog-FieldMask']
    assert 'places.id' in mask
    assert all(field not in mask for field in ('reviews', 'photos', 'rating'))
    assert not Restaurant.objects.filter(source='google').exists()

    selection = response.context['places'][0]['selection']
    selection_url = reverse('food:select_google')
    response = client.post(selection_url, {'selection': selection, 'action': 'rate'})
    item = Restaurant.objects.get(source='google')
    assert item.pk != osm.pk and item.external_id == 'mock-cafe-01'
    assert not item.address and item.latitude is None and item.longitude is None
    assert item.name == 'Google Maps listing'
    assert response.url == reverse('food:rate', args=[item.pk])
    assert b'Demo Market Road' not in client.get(response.url).content
    assert places[-1][0] == 'GET'
    assert client.post(response.url, {'quality': 5, 'hygiene': 4, 'value': 3, 'spending': 140}).status_code == 302
    assert Rating.objects.get(restaurant=item, user=owner).quality == 5
    client.post(selection_url, {'selection': selection, 'action': 'save'})
    assert Restaurant.objects.filter(source='google').count() == 1
    assert Saved.objects.filter(restaurant=item, user=owner).exists()
    assert client.post(selection_url, {'selection': selection + 'forged', 'action': 'rate'}).status_code == 302
    assert Restaurant.objects.filter(source='google').count() == 1

    response = client.get('/food/?q=Market')
    assert places[-1][1].endswith(':searchText')
    assert 'Market' in places[-1][3]['textQuery']
    assert response.context['places'][0]['rating']['count'] == 1
    for number in range(2):
        user = django_user_model.objects.create_user(f'voter-{number}', email=f'voter-{number}@example.test')
        Rating.objects.create(restaurant=item, user=user, quality=5, hygiene=4, value=3)
    from .scoring import invalidate
    invalidate(item.pk)
    response = client.get('/food/?q=Market&preset=quality')
    assert response.context['places'][0]['rating']['score'] == Decimal('80')


@pytest.mark.django_db
def test_inline_google_rating_and_save_never_fetch_provider_details(client, places, django_user_model):
    owner = django_user_model.objects.create_user('inline-reviewer', email='inline@example.test')
    client.force_login(owner)
    page = client.get('/food/?city=Anantapur')
    token = page.context['places'][0]['selection']
    headers = {'HTTP_X_FOOD_EXPERIENCE': '1'}
    actions = client.post('/food/places/select/', {'selection': token, 'action': 'rate'}, **headers).json()
    form = client.get(actions['rate_url'], **headers)
    assert b'Submit My Experience' in form.content
    assert b'checked' not in form.content
    assert client.post(actions['rate_url'], {'quality': 5}, **headers).status_code == 422
    update = client.post(actions['rate_url'], {'quality': 5, 'hygiene': 4, 'value': 3}, **headers)
    assert update.status_code == 200 and 'data-count="1"' in update.json()['metrics']
    assert client.post(actions['save_url'], {'action': 'save'}, **headers).json() == {'saved': True}
    assert len(places) == 1


@pytest.mark.django_db
def test_offline_picker_and_confirmed_search(client, places):
    town = client.get('/food/locations/', {'q': 'Kandukur'}).json()['locations'][0]
    assert 'Andhra Pradesh, India' in town['label']
    locality = client.get('/food/locations/', {'q': 'Indiranagar'}).json()['locations']
    assert any('Maharashtra' in row['label'] for row in locality)
    duplicates = client.get('/food/locations/', {'q': 'Aurangabad'}).json()['locations']
    assert any('Maharashtra' in row['label'] for row in duplicates)
    assert any('Bihar' in row['label'] for row in duplicates)
    assert any('France' in row['label'] for row in
               client.get('/food/locations/', {'q': 'Paris'}).json()['locations'])
    assert not client.get('/food/locations/', {'q': 'Nonexistent Locality Verify'}).json()['locations']
    assert places == []
    assert client.get('/food/', {'city': town['label'], 'place': town['id']}).context['places']
    assert places[0][1].endswith(':searchNearby')
    assert client.cookies['food_place'].value == town['id']
    assert client.get('/food/', {'city': 'Example Ward, Test Country'}).context['places']
    assert places[1][1].endswith(':searchText')
    assert 'Example Ward, Test Country' in places[1][3]['textQuery']
    assert 'locationBias' not in places[1][3]


@pytest.mark.django_db
def test_shared_quota_counts_failures_without_retry_and_fallback(client, places, settings, monkeypatch):
    Restaurant.objects.create(source='osm', external_id='node/203', name='OSM fallback',
                              category='cafe', status='active', latitude='14.682', longitude='77.601')
    settings.GOOGLE_PLACES_DAILY_LIMIT = 2
    assert client.get('/food/?city=Anantapur').status_code == 200

    def unavailable(*args):
        places.append(args)
        raise google_places.PlacesUnavailable('Google Places is unavailable right now.')

    monkeypatch.setattr(google_places, '_transport', unavailable)
    response = client.get('/food/?q=cafe')
    assert b'OSM fallback' in client.get('/food/?city=Anantapur').content
    assert 'unavailable' in response.context['places_notice']
    assert 'search limit' in client.get('/food/?city=Anantapur').context['places_notice']
    assert len(places) == 2
    assert PlacesUsage.objects.get(bucket='places').count == 2
    assert not PlacesLease.objects.exists()


@pytest.mark.django_db
def test_inflight_duplicate_does_not_reserve_quota(places, monkeypatch, rf):
    from django.contrib.auth.models import AnonymousUser

    request = rf.get('/food/?city=Anantapur')
    request.user = AnonymousUser()
    request.session = {}
    original = google_places._transport

    def concurrent(*args):
        with pytest.raises(google_places.PlacesUnavailable, match='already running'):
            google_places.search(request, 14.682, 77.601, 5, '', 'Anantapur')
        return original(*args)

    monkeypatch.setattr(google_places, '_transport', concurrent)
    assert google_places.search(request, 14.682, 77.601, 5, '', 'Anantapur')
    assert len(places) == 1
    assert PlacesUsage.objects.get(bucket='places').count == 1


@pytest.mark.django_db
def test_missing_key_discovers_only_local_listings(client, places, settings):
    settings.GOOGLE_PLACES_API_KEY = ''
    response = client.get('/food/?city=Anantapur')
    assert response.status_code == 200
    assert 'Google Places is off' in response.context['places_notice']
    assert places == []


@pytest.mark.django_db
def test_google_trip_export_uses_only_identity_and_a_generic_label(client, places, django_user_model):
    from datetime import date

    user = django_user_model.objects.create_user('traveler', email='food-traveler@example.test')
    client.force_login(user)
    item = Restaurant.objects.create(source='google', external_id='mock-cafe-01',
        name='Google Maps listing', category='other', status='active')
    trip = Trip.objects.create(owner=user, name='Review', destination='Anantapur',
                               start=date(2027, 1, 8), end=date(2027, 1, 9))
    response = client.post(reverse('food:integration', args=[item.pk, 'trip']),
                           {'trip': trip.pk, 'day': '2027-01-08'})
    assert response.status_code == 302
    stop = Activity.objects.get(trip=trip)
    assert stop.title == 'Dining stop'
    assert not (stop.address or stop.location or stop.coordinates)
    assert 'query_place_id=mock-cafe-01' in stop.map_url
    assert 'destination_place_id=mock-cafe-01' in enrich(stop, trip).directions
    assert not places
