"""Traditional timing fractions and nakshatra ghati rules."""

from .panchangam_ephemeris import NAKSHATRA_SPAN, boundary, lunar, next_boundary, sector

# Monday to Sunday. Values are zero-based slices.
RAHU = (1, 6, 3, 4, 5, 2, 7)
YAMAGANDA = (3, 2, 1, 0, 6, 5, 4)
GULIKA = (5, 4, 3, 2, 1, 0, 6)
DUR = ((8, 11), (3,), (7,), (5, 11), (3, 8), (0, 1), (13,))
VARJYAM = (50, 24, 30, 40, 14, 21, 30, 20, 32, 30, 20, 18, 21, 20, 14, 14, 10, 14,
           56, 24, 20, 10, 10, 18, 16, 24, 30)
AMRITA = (42, 48, 54, 52, 38, 35, 54, 44, 56, 54, 44, 42, 45, 44, 38, 38, 34, 38,
          44, 48, 44, 34, 34, 42, 40, 48, 54)


def daylight_windows(weekday, sunrise, sunset, previous_sunset, next_sunrise):
    eighth = (sunset - sunrise) / 8
    muhurta = (sunset - sunrise) / 15
    night = (next_sunrise - sunset) / 15
    predawn = (sunrise - previous_sunset) / 15
    dur = [(sunrise + i * muhurta, sunrise + (i + 1) * muhurta) for i in DUR[weekday]]
    if weekday == 1:
        dur.append((sunset + 6 * night, sunset + 7 * night))
    return {
        'Rahu Kalam': [(sunrise + RAHU[weekday] * eighth, sunrise + (RAHU[weekday] + 1) * eighth)],
        'Yamagandam': [(sunrise + YAMAGANDA[weekday] * eighth, sunrise + (YAMAGANDA[weekday] + 1) * eighth)],
        'Gulika Kalam': [(sunrise + GULIKA[weekday] * eighth, sunrise + (GULIKA[weekday] + 1) * eighth)],
        'Durmuhurtham': dur,
        'Abhijit Muhurtham': [] if weekday == 2 else [(sunrise + 7 * muhurta, sunrise + 8 * muhurta)],
        'Brahma Muhurtham': [(sunrise - 2 * predawn, sunrise - predawn)],
    }


def star_windows(sunrise, next_sunrise, to_local):
    windows = {'Varjyam': [], 'Amrita Ghadiyalu': []}
    index = sector(lunar(sunrise), NAKSHATRA_SPAN)
    start = boundary(lunar, sunrise.AddDays(-1.4), sunrise, index * NAKSHATRA_SPAN)
    end = next_boundary(lunar, sunrise, NAKSHATRA_SPAN, 1.4)
    while start.ut < next_sunrise.ut:
        ghati = (end.ut - start.ut) / 60
        for label, offsets in (('Varjyam', VARJYAM), ('Amrita Ghadiyalu', AMRITA)):
            first = start.AddDays(ghati * offsets[index])
            last = first.AddDays(4 * ghati)
            if first.ut < next_sunrise.ut and last.ut > sunrise.ut:
                windows[label].append((to_local(first), to_local(last)))
        start = end
        index = (index + 1) % 27
        end = boundary(lunar, start, start.AddDays(1.4), (index + 1) * NAKSHATRA_SPAN % 360)
    return windows
