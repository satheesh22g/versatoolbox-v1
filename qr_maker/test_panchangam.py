from datetime import UTC, date, datetime, time, timedelta

import pytest

from qr_maker.panchangam import LOCAL, calendar_day, named_elements
from qr_maker.panchangam_ephemeris import ephemeris_time, lahiri


def test_hyderabad_reference_day():
    # https://tithi.spiritualmarg.com/panchang/hyderabad/2025-01-14
    result = calendar_day(date(2025, 1, 14), 'Hyderabad')
    assert (result['paksham'], result['tithi'], result['karana']) == ('Krishna', 'Padyami', 'Balava')
    for name, expected in {
        'sunrise': datetime(2025, 1, 14, 6, 49, tzinfo=LOCAL),
        'sunset': datetime(2025, 1, 14, 18, 1, tzinfo=LOCAL),
        'tithi_end': datetime(2025, 1, 15, 3, 22, tzinfo=LOCAL),
        'karana_end': datetime(2025, 1, 14, 15, 35, tzinfo=LOCAL),
        'rahu_start': datetime(2025, 1, 14, 15, 13, tzinfo=LOCAL),
    }.items():
        assert abs(result[name] - expected) < timedelta(minutes=2)


def test_panchangam_daily_and_monthly_routes(client):
    day = client.get('/panchangam/', {'date': '2025-01-14', 'city': 'Hyderabad'})
    assert day.status_code == 200
    assert b'06:49' in day.content
    assert b'Krishna Padyami' in day.content

    month = client.get('/panchangam/', {'date': '2024-02-15', 'view': 'month', 'lang': 'te'})
    assert month.status_code == 200
    assert len(month.context['days']) == 29
    assert 'వ' in month.context['days'][0]['weekday']

@pytest.mark.parametrize(('city', 'day', 'rise', 'setting'), [
    # Tithika Makara Sankranti 2025 and Vedangam's Jan 14 city table.
    ('Anantapur', date(2025, 1, 14), (6, 48), (18, 9)),
    ('Tirupati', date(2025, 1, 14), (6, 39), (18, 4)),
    ('Vijayawada', date(2025, 1, 14), (6, 39), (17, 54)),
    # telugucalendar.org/video/2025/vijayawada/march-30.php
    ('Vijayawada', date(2025, 3, 30), (6, 4), (18, 20)),
])
def test_local_horizons(city, day, rise, setting):
    result = calendar_day(day, city)
    assert abs(result['sunrise'] - datetime.combine(day, time(*rise), LOCAL)) < timedelta(minutes=2)
    assert abs(result['sunset'] - datetime.combine(day, time(*setting), LOCAL)) < timedelta(minutes=2)


def test_sidereal_reference_and_transition_boundaries():
    # Published IAE 1989 value reproduced in the Swiss Ephemeris reference.
    at = ephemeris_time(datetime(1990, 1, 1, 11, 59, tzinfo=UTC))
    assert abs(lahiri(at) - (23 + 43 / 60 + 2.62 / 3600)) < 2 / 3600

    result = calendar_day(date(2025, 1, 14), 'Vijayawada')
    assert (result['nakshatra'], result['pada'], result['yoga'], result['rasi']) == (
        'Punarvasu', 4, 'Vishkambha', 'Karkataka',
    )
    assert abs(result['nakshatra_end'] - datetime(2025, 1, 14, 10, 16, tzinfo=LOCAL)) < timedelta(minutes=2)
    assert abs(result['yoga_end'] - datetime(2025, 1, 15, 2, 58, tzinfo=LOCAL)) < timedelta(minutes=2)
    assert abs(result['timings']['Amrita Ghadiyalu'][0][0] -
               datetime(2025, 1, 14, 7, 55, tzinfo=LOCAL)) < timedelta(minutes=2)
    assert abs(result['timings']['Durmuhurtham'][1][0] -
               datetime(2025, 1, 14, 23, 0, tzinfo=LOCAL)) < timedelta(minutes=2)
    delta = timedelta(seconds=3)
    for label in ('nakshatra', 'pada', 'yoga', 'tithi', 'karana'):
        event = result[label + '_end']
        before = named_elements(ephemeris_time(event - delta))
        after = named_elements(ephemeris_time(event + delta))
        assert before[label] == result[label]
        assert after[label] != result[label]


@pytest.mark.parametrize(('day', 'festival'), [
    ('2025-01-10', 'Vaikuntha (Mukkoti) Ekadashi'),
    ('2025-01-14', 'Makara Sankranti'),
    ('2025-02-26', 'Maha Shivaratri'),
    ('2025-03-30', 'Ugadi'),
    ('2025-04-06', 'Sri Rama Navami'),
    ('2025-08-15', 'Krishna Janmashtami (Smarta)'),
    ('2025-08-16', 'Sri Krishna Ashtami (sunrise observance)'),
    ('2025-08-27', 'Vinayaka Chavithi'),
    ('2025-10-02', 'Dasara (Vijayadashami)'),
    ('2025-10-20', 'Deepavali'),
    ('2026-03-19', 'Ugadi'),
])
def test_festival_occurs_once(day, festival):
    day = date.fromisoformat(day)
    results = [calendar_day(day + timedelta(days=offset), 'Hyderabad', monthly=True)['festivals']
               for offset in (-1, 0, 1)]
    assert [festival in names for names in results] == [False, True, False]


def test_amanta_year_leap_and_skipped_months():
    def at(day):
        return calendar_day(date.fromisoformat(day), 'Hyderabad', monthly=True)

    before, new_year = at('2025-03-29'), at('2025-03-30')
    assert (before['masam'], before['samvatsaram']) == ('Phalgunam', 'Krodhi')
    assert (new_year['masam'], new_year['samvatsaram']) == ('Chaitram', 'Visvavasu')
    first, second = at('2023-07-18'), at('2023-08-17')
    assert first['masam'] == second['masam'] == 'Sravanam'
    assert first['adhika'] and not second['adhika']
    assert at('1983-01-18')['kshaya'] == 'Magham'


def test_birth_uses_recorded_instant_and_rejects_ambiguous_local_time(client):
    payload = {'birth_date': '2025-01-14', 'birth_time': '06:49:15',
               'city': 'Hyderabad', 'zone': 'Asia/Kolkata'}
    result = client.post('/panchangam/', payload)
    assert result.status_code == 200
    assert result['Cache-Control'] == 'private, no-store'
    assert result.context['birth']['pada'] == 4
    assert result.context['birth']['nakshatra'] == 'Punarvasu'
    utc = client.post('/panchangam/', {**payload, 'birth_time': '01:19:15', 'zone': 'UTC'})
    assert utc.context['birth']['karana'] == result.context['birth']['karana']
    invalid = client.post('/panchangam/', {**payload, 'birth_date': '2025-11-02',
                                          'birth_time': '01:30', 'zone': 'America/New_York'})
    assert invalid.context['birth'] is None
    assert 'ambiguous' in str(invalid.context['birth_form'].errors)
