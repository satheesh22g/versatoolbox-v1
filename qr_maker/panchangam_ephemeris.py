"""Geocentric Astronomy Engine positions and Lahiri sector boundaries."""

from datetime import UTC, datetime

from astronomy import EclipticGeoMoon, MoonPhase, SunPosition, Time

NAKSHATRA_SPAN = 360 / 27


def ephemeris_time(instant: datetime) -> Time:
    utc = instant.astimezone(UTC)
    return Time.Make(utc.year, utc.month, utc.day, utc.hour, utc.minute,
                     utc.second + utc.microsecond / 1_000_000)


def lahiri(at: Time) -> float:
    # IAE mean polynomial, from the Besselian 1900 epoch.
    t = (at.tt + 36524.68648) / 36525
    return 22 + 27 / 60 + (37.69 + 5025.64 * t + 1.11 * t * t) / 3600


def true_offset(at: Time) -> float:
    # Apply the dominant nutation-in-longitude terms to match true-of-date positions.
    from math import radians, sin

    t = at.tt / 36525
    node = radians(125.04452 - 1934.136261 * t)
    sun = radians(280.4665 + 36000.7698 * t)
    moon = radians(218.3165 + 481267.8813 * t)
    nutation = -17.20 * sin(node) - 1.32 * sin(2 * sun) - .23 * sin(2 * moon) + .21 * sin(2 * node)
    return lahiri(at) + nutation / 3600


def solar(at: Time) -> float:
    return (SunPosition(at).elon - true_offset(at)) % 360


def lunar(at: Time) -> float:
    return (EclipticGeoMoon(at).lon - true_offset(at)) % 360


def yoga_angle(at: Time) -> float:
    return (solar(at) + lunar(at)) % 360


def sector(angle: float, width: float) -> int:
    return int(angle % 360 / width)


def boundary(angle_at, start: Time, end: Time, target: float) -> Time:
    """Bisect a bracket with one forward crossing, including the 360° wrap."""
    def offset(at):
        return (angle_at(at) - target + 180) % 360 - 180

    lo, hi = start.ut, end.ut
    if offset(start) > 0 or offset(end) < 0:
        raise ValueError('The requested longitude is outside its transition bracket.')
    while (hi - lo) * 86400 > .25:
        middle = (lo + hi) / 2
        if offset(Time(middle)) >= 0:
            hi = middle
        else:
            lo = middle
    return Time(hi)


def next_boundary(angle_at, at: Time, width: float, max_days: float) -> Time:
    target = (sector(angle_at(at), width) + 1) * width % 360
    return boundary(angle_at, at, at.AddDays(max_days), target)


def elements(at: Time) -> dict:
    sun, moon, phase = solar(at), lunar(at), MoonPhase(at)
    return {
        'ayanamsa': lahiri(at), 'solar': sun, 'lunar': moon,
        'tithi_index': sector(phase, 12), 'karana_index': sector(phase, 6),
        'nakshatra_index': sector(moon, NAKSHATRA_SPAN),
        'pada': sector(moon, NAKSHATRA_SPAN / 4) % 4 + 1,
        'yoga_index': sector(sun + moon, NAKSHATRA_SPAN),
        'rasi_index': sector(moon, 30),
    }
