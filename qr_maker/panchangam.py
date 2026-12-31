"""Sunrise-based Telugu calendar calculations using Astronomy Engine."""

from datetime import UTC, date, datetime, time, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

from astronomy import Body, Direction, Observer, SearchMoonPhase, SearchRiseSet, Time

from .panchangam_calendar import calendar_elements
from .panchangam_ephemeris import NAKSHATRA_SPAN, elements, ephemeris_time, lunar, next_boundary, yoga_angle
from .panchangam_festivals import festivals
from .panchangam_timings import daylight_windows, star_windows

LOCAL = ZoneInfo('Asia/Kolkata')
CITIES = {
    'Anantapur': (14.68, 77.60),
    'Tirupati': (13.63, 79.42),
    'Kurnool': (15.83, 78.04),
    'Kadapa': (14.47, 78.82),
    'Vijayawada': (16.51, 80.65),
    'Visakhapatnam': (17.69, 83.22),
    'Hyderabad': (17.39, 78.49),
}
TITHIS = (
    'Padyami', 'Vidiya', 'Tadiya', 'Chavithi', 'Panchami', 'Shashti', 'Saptami',
    'Ashtami', 'Navami', 'Dashami', 'Ekadashi', 'Dwadashi', 'Trayodashi', 'Chaturdashi',
)
TELUGU_TITHIS = (
    'పాడ్యమి', 'విదియ', 'తదియ', 'చవితి', 'పంచమి', 'షష్ఠి', 'సప్తమి',
    'అష్టమి', 'నవమి', 'దశమి', 'ఏకాదశి', 'ద్వాదశి', 'త్రయోదశి', 'చతుర్దశి',
)
KARANAS = ('Bava', 'Balava', 'Kaulava', 'Taitila', 'Garaja', 'Vanija', 'Vishti')
TELUGU_KARANAS = ('బవ', 'బాలవ', 'కౌలవ', 'తైతిల', 'గరజ', 'వణిజ', 'విష్టి')
WEEKDAYS = ('సోమవారం', 'మంగళవారం', 'బుధవారం', 'గురువారం', 'శుక్రవారం', 'శనివారం', 'ఆదివారం')


NAKSHATRAS = (
    'Ashwini', 'Bharani', 'Krittika', 'Rohini', 'Mrigashira', 'Ardra', 'Punarvasu', 'Pushya',
    'Ashlesha', 'Magha', 'Purva Phalguni', 'Uttara Phalguni', 'Hasta', 'Chitra', 'Swati',
    'Vishakha', 'Anuradha', 'Jyeshtha', 'Mula', 'Purva Ashadha', 'Uttara Ashadha',
    'Shravana', 'Dhanishta', 'Shatabhisha', 'Purva Bhadrapada', 'Uttara Bhadrapada', 'Revati',
)
TELUGU_NAKSHATRAS = (
    'అశ్విని', 'భరణి', 'కృత్తిక', 'రోహిణి', 'మృగశిర', 'ఆరుద్ర', 'పునర్వసు', 'పుష్యమి',
    'ఆశ్లేష', 'మఖ', 'పుబ్బ', 'ఉత్తర', 'హస్త', 'చిత్త', 'స్వాతి', 'విశాఖ', 'అనూరాధ',
    'జ్యేష్ఠ', 'మూల', 'పూర్వాషాఢ', 'ఉత్తరాషాఢ', 'శ్రవణం', 'ధనిష్ఠ', 'శతభిషం',
    'పూర్వాభాద్ర', 'ఉత్తరాభాద్ర', 'రేవతి',
)
YOGAS = (
    'Vishkambha', 'Priti', 'Ayushman', 'Saubhagya', 'Shobhana', 'Atiganda', 'Sukarma',
    'Dhriti', 'Shula', 'Ganda', 'Vriddhi', 'Dhruva', 'Vyaghata', 'Harshana', 'Vajra', 'Siddhi',
    'Vyatipata', 'Variyana', 'Parigha', 'Shiva', 'Siddha', 'Sadhya', 'Shubha', 'Shukla',
    'Brahma', 'Indra', 'Vaidhriti',
)
RASIS = ('Mesha', 'Vrishabha', 'Mithuna', 'Karkataka', 'Simha', 'Kanya',
         'Tula', 'Vrischika', 'Dhanus', 'Makara', 'Kumbha', 'Meena')
TELUGU_YOGAS = ('విష్కంభ', 'ప్రీతి', 'ఆయుష్మాన్', 'సౌభాగ్య', 'శోభన', 'అతిగండ', 'సుకర్మ',
                'ధృతి', 'శూల', 'గండ', 'వృద్ధి', 'ధ్రువ', 'వ్యాఘాత', 'హర్షణ', 'వజ్ర', 'సిద్ధి',
                'వ్యతీపాత', 'వరీయాన్', 'పరిఘ', 'శివ', 'సిద్ధ', 'సాధ్య', 'శుభ', 'శుక్ల',
                'బ్రహ్మ', 'ఇంద్ర', 'వైధృతి')
TELUGU_RASIS = ('మేషం', 'వృషభం', 'మిథునం', 'కర్కాటకం', 'సింహం', 'కన్య', 'తుల',
                'వృశ్చికం', 'ధనుస్సు', 'మకరం', 'కుంభం', 'మీనం')


def local_time(event: Time | None) -> datetime | None:
    return event.Utc().replace(tzinfo=UTC).astimezone(LOCAL) if event else None


def named_elements(at: Time, telugu: bool = False) -> dict:
    values = elements(at)
    tithi, half = values['tithi_index'], values['karana_index']
    special = {14: 'పౌర్ణమి', 29: 'అమావాస్య'} if telugu else {14: 'Pournami', 29: 'Amavasya'}
    fixed = {0: 'కింస్తుఘ్న', 57: 'శకుని', 58: 'చతుష్పాద', 59: 'నాగ'} if telugu else {
        0: 'Kimstughna', 57: 'Shakuni', 58: 'Chatushpada', 59: 'Naga',
    }
    tithis = TELUGU_TITHIS if telugu else TITHIS
    karanas = TELUGU_KARANAS if telugu else KARANAS
    values.update(
        tithi=special[tithi] if tithi in special else tithis[tithi % 15],
        paksham=('శుక్ల', 'కృష్ణ')[tithi // 15] if telugu else ('Shukla', 'Krishna')[tithi // 15],
        karana=fixed.get(half, karanas[(half - 1) % 7]),
        nakshatra=(TELUGU_NAKSHATRAS if telugu else NAKSHATRAS)[values['nakshatra_index']],
        yoga=(TELUGU_YOGAS if telugu else YOGAS)[values['yoga_index']],
        rasi=(TELUGU_RASIS if telugu else RASIS)[values['rasi_index']],
    )
    return values


@lru_cache(maxsize=512)
def solar_horizon(day, city):
    start = ephemeris_time(datetime.combine(day, time.min, LOCAL))
    observer = Observer(*CITIES[city], 0)
    return tuple(SearchRiseSet(Body.Sun, observer, direction, start, 1)
                 for direction in (Direction.Rise, Direction.Set))


def calendar_day(day: date, city: str, telugu: bool = False, *, monthly: bool = False) -> dict:
    sunrise, sunset = solar_horizon(day, city)
    tomorrow = solar_horizon(day + timedelta(days=1), city)
    yesterday = solar_horizon(day - timedelta(days=1), city)
    next_sunrise = tomorrow[0]
    result = {
        'date': day, 'weekday': WEEKDAYS[day.weekday()] if telugu else day.strftime('%A'),
        'sunrise': local_time(sunrise), 'sunset': local_time(sunset),
    }
    if not sunrise:
        return result
    result.update(named_elements(sunrise, telugu))
    result.update(calendar_elements(sunrise, day.year, day.month, telugu))
    result['festivals'] = []
    if all((*yesterday, sunset, *tomorrow)):
        result['festivals'] = festivals((
            (*yesterday, sunrise), (sunrise, sunset, next_sunrise),
            (*tomorrow, solar_horizon(day + timedelta(days=2), city)[0]),
        ))
    if monthly:
        return result
    start = ephemeris_time(datetime.combine(day, time.min, LOCAL))
    observer = Observer(*CITIES[city], 0)
    result.update(
        moonrise=local_time(SearchRiseSet(Body.Moon, observer, Direction.Rise, start, 1)),
        moonset=local_time(SearchRiseSet(Body.Moon, observer, Direction.Set, start, 1)),
        tithi_end=local_time(SearchMoonPhase((result['tithi_index'] + 1) * 12 % 360, sunrise, 3)),
        karana_end=local_time(SearchMoonPhase((result['karana_index'] + 1) * 6 % 360, sunrise, 2)),
        nakshatra_end=local_time(next_boundary(lunar, sunrise, NAKSHATRA_SPAN, 1.4)),
        yoga_end=local_time(next_boundary(yoga_angle, sunrise, NAKSHATRA_SPAN, 1.4)),
        pada_end=local_time(next_boundary(lunar, sunrise, NAKSHATRA_SPAN / 4, .5)),
    )
    if sunset and yesterday[1] and next_sunrise:
        windows = daylight_windows(day.weekday(), local_time(sunrise), local_time(sunset),
                                   local_time(yesterday[1]), local_time(next_sunrise))
        windows.update(star_windows(sunrise, next_sunrise, local_time))
        result['timings'] = windows
        result['rahu_start'], result['rahu_end'] = windows['Rahu Kalam'][0]
    return result
