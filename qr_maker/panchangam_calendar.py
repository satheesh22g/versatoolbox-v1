"""Telugu Amanta month and southern Jovian year conventions."""

from functools import lru_cache

from astronomy import SearchMoonPhase, Time

from .panchangam_ephemeris import sector, solar

MONTHS = ('Chaitram', 'Vaisakham', 'Jyeshtham', 'Ashadham', 'Sravanam', 'Bhadrapadam',
          'Aswayujam', 'Karthikam', 'Margasiram', 'Pushyam', 'Magham', 'Phalgunam')
TELUGU_MONTHS = ('చైత్రం', 'వైశాఖం', 'జ్యేష్ఠం', 'ఆషాఢం', 'శ్రావణం', 'భాద్రపదం',
                 'ఆశ్వయుజం', 'కార్తీకం', 'మార్గశిరం', 'పుష్యం', 'మాఘం', 'ఫాల్గుణం')
TELUGU_RITUS = ('వసంత', 'గ్రీష్మ', 'వర్ష', 'శరద్', 'హేమంత', 'శిశిర')
RITUS = ('Vasanta', 'Grishma', 'Varsha', 'Sharad', 'Hemanta', 'Shishira')
YEARS = (
    'Prabhava', 'Vibhava', 'Shukla', 'Pramoduta', 'Prajotpatti', 'Angirasa', 'Srimukha', 'Bhava',
    'Yuva', 'Dhata', 'Eeswara', 'Bahudhanya', 'Pramadi', 'Vikrama', 'Vrisha', 'Chitrabhanu',
    'Swabhanu', 'Tarana', 'Parthiva', 'Vyaya', 'Sarvajit', 'Sarvadhari', 'Virodhi', 'Vikruti',
    'Khara', 'Nandana', 'Vijaya', 'Jaya', 'Manmatha', 'Durmukhi', 'Hevilambi', 'Vilambi',
    'Vikari', 'Sharvari', 'Plava', 'Subhakritu', 'Sobhakritu', 'Krodhi', 'Visvavasu', 'Parabhava',
    'Plavanga', 'Kilaka', 'Saumya', 'Sadharana', 'Virodhikritu', 'Paridhavi', 'Pramadicha',
    'Ananda', 'Rakshasa', 'Nala', 'Pingala', 'Kalayukti', 'Siddharthi', 'Raudri', 'Durmati',
    'Dundubhi', 'Rudhirodgari', 'Raktakshi', 'Krodhana', 'Akshaya',
)


@lru_cache(maxsize=1024)
def lunation(ut: float) -> tuple:
    at = Time(ut)
    previous = SearchMoonPhase(0, at, -31)
    following = SearchMoonPhase(0, at, 31)
    start = sector(solar(previous), 30)
    ingresses = (sector(solar(following), 30) - start) % 12
    index = (start + 1) % 12
    return index, ingresses == 0, (index + 1) % 12 if ingresses == 2 else None, previous, following


def calendar_elements(at: Time, year: int, civil_month: int, telugu: bool = False) -> dict:
    index, adhika, missing, _, _ = lunation(at.ut)
    year -= civil_month <= 4 and index >= 9
    solar_sign = sector(solar(at), 30)
    months = TELUGU_MONTHS if telugu else MONTHS
    return {
        'month_index': index, 'masam': months[index], 'adhika': adhika,
        'kshaya': months[missing] if missing is not None else None,
        'samvatsaram': YEARS[(year - 1987) % 60], 'ritu': (TELUGU_RITUS if telugu else RITUS)[index // 2],
        'ayana': 'Uttarayana' if solar_sign in (9, 10, 11, 0, 1, 2) else 'Dakshinayana',
    }
