"""Select observance days by local ritual windows, using Amanta month numbers."""

from astronomy import MoonPhase, SearchMoonPhase

from .panchangam_calendar import lunation
from .panchangam_ephemeris import boundary, solar

RULES = (
    ('Ugadi', 0, 0, 'sunrise'),
    ('Sri Rama Navami', 0, 8, 'midday'),
    ('Vinayaka Chavithi', 5, 3, 'midday'),
    ('Dasara (Vijayadashami)', 6, 9, 'afternoon'),
    ('Deepavali', 6, 29, 'pradosha'),
    ('Maha Shivaratri', 10, 28, 'nishita'),
    ('Krishna Janmashtami (Smarta)', 4, 22, 'nishita'),
    ('Sri Krishna Ashtami (sunrise observance)', 4, 22, 'sunrise'),
)


FESTIVAL_TITHIS = {rule[2] for rule in RULES} | {10, 25}


def ritual_window(day, convention):
    rise, setting, next_rise = (item.ut for item in day)
    length = setting - rise
    night = next_rise - setting
    return {
        'sunrise': (rise, rise),
        'midday': (rise + .4 * length, rise + .6 * length),
        'afternoon': (rise + .6 * length, rise + .8 * length),
        'pradosha': (setting, setting + .2 * night),
        'nishita': (setting + 7 * night / 15, setting + 8 * night / 15),
    }[convention]


def matches_dates(days, start, end, convention):
    scores = []
    for day in days:
        first, last = ritual_window(day, convention)
        if first == last:
            score = float(start.ut <= first < end.ut)
        else:
            score = max(0, min(last, end.ut) - max(first, start.ut))
        scores.append(score)
    if any(scores):
        return scores.index(max(scores))
    # If the tithi is skipped at the designated clock time, use its overlap
    # with the sunrise day. This also covers a skipped sunrise tithi.
    scores = [max(0, min(day[2].ut, end.ut) - max(day[0].ut, start.ut)) for day in days]
    return scores.index(max(scores)) if any(scores) else None


def festivals(days):
    today = days[1]
    sunrise, sunset, next_sunrise = today
    names = []
    if 268 <= solar(sunrise) < 270 and 270 <= solar(next_sunrise) < 272:
        ingress = boundary(solar, sunrise, next_sunrise, 270)
        if ingress.ut <= sunset.ut:
            names.append('Makara Sankranti')
    previous_sunset = days[0][1]
    if 268 <= solar(previous_sunset) < 270 <= solar(sunrise) < 272:
        names.append('Makara Sankranti')

    possible = int(MoonPhase(sunrise) // 12)
    for index in ((possible - 1) % 30, possible, (possible + 1) % 30, (possible + 2) % 30):
        if index not in FESTIVAL_TITHIS:
            continue
        start = SearchMoonPhase(index * 12, sunrise.AddDays(-3), 6)
        if not start:
            continue
        end = SearchMoonPhase((index + 1) * 12 % 360, start.AddDays(.1), 2)
        month, adhika, _, _, _ = lunation((start.ut + end.ut) / 2)
        for name, target_month, target_tithi, convention in RULES:
            if (month, index) == (target_month, target_tithi) and not adhika:
                if matches_dates(days, start, end, convention) == 1:
                    names.append(name)
        if index in (10, 25) and matches_dates(days, start, end, 'sunrise') == 1:
            name = {(3, 10): 'Toli Ekadashi', (7, 10): 'Prabodhini Ekadashi'}.get((month, index))
            if index == 10 and 240 <= solar(sunrise) < 270:
                name = 'Vaikuntha (Mukkoti) Ekadashi'
            default = 'Shukla Ekadashi' if index == 10 else 'Krishna Ekadashi'
            names.append(name if name and not adhika else default)
    return names
