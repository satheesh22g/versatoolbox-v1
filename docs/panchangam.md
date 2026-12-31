# Telugu Panchangam

The original workspace calculated sunrise, sunset, moonrise, moonset, tithi,
karana and Rahu Kalam using Astronomy Engine. The remaining fields were absent
from both the service output and the template.

| Field | Original gap | Implementation |
| --- | --- | --- |
| Solar and lunar longitudes, Lahiri ayanamsa | Ephemeris already available. The app never converted its longitude frame. | Geocentric true-of-date ecliptic positions with the IAE Lahiri mean polynomial and dominant nutation terms for the frame conversion. |
| Nakshatra, pada, yoga, moon rasi | Sector formulas and transition search were missing. | Moon sectors of 13°20′ and quarters of 3°20′, sum of sidereal solar and lunar longitude for yoga sectors, and 30° moon signs. |
| Masam, Samvatsaram, Ritu, Ayana, Adhika and Kshaya | The new-moon solver already existed. Amanta and solar-ingress rules were missing. | Bound each lunation by consecutive new moons. The month is assigned from the sidereal sign occupied by the Sun at the opening new moon. Zero ingresses mark Adhika. Two mark the following month name as skipped. Apply paired lunar months for ritu and the Makara/Karka ingresses for the sidereal ayana. The south Indian 60-name cycle is anchored at Prabhava in 1987 and changes at the start of Chaitram. |
| Traditional timings | Only the Rahu weekday mapping existed. | Eight daylight segments for Rahu, Yamaganda and Gulika. Fifteen daylight/night segments for Durmuhurtham, Abhijit and Brahma. Nakshatra-length ghati tables for Varjyam and Amrita. |
| Festivals | No observance rules or events. | Derive tithi intervals and evaluate their overlap with the applicable ritual window. Determine Sankranti from the solar longitude crossing. |
| Birth calculations | No time, time-zone or location form and no reusable moment calculation. | Validate the birth instant with an IANA zone, then evaluate the same geocentric classifications at the supplied time. The location identifies the record. |

## Conventions and precision

- Calendar days use city-center coordinates in seven supported cities and
  India Standard Time. The tithi, karana, nakshatra, pada, yoga, moon rasi
  and lunar month displayed are the ones in effect at local sunrise. The
  transition column gives the end of that element, including the next civil
  date when needed. Moonrise and moonset are scoped to the local civil date.
- The existing dependency is [Astronomy Engine](https://github.com/cosinekitty/astronomy),
  licensed under [MIT](https://github.com/cosinekitty/astronomy/blob/master/LICENSE).
  The [Swiss Ephemeris technical reference](https://www.astro.com/swisseph/swisseph3.htm?lang=e)
  reproduces the IAE Lahiri formula and comparison values. Swiss Ephemeris
  code, binaries and ephemeris files are not bundled or used at runtime.
  No new dependency or ephemeris download is required.
- Transition bisection uses a 0.25-second numerical bracket. This is solver
  precision only. Display times are truncated to the minute. Horizon times
  depend on coordinates, altitude, refraction and limb conventions. The
  tested fixture tolerances are two minutes, with no claim of that accuracy
  for every location and historical year. Births close to a boundary can
  change classification across ephemerides. The app rejects ambiguous or
  nonexistent DST wall times and accepts the same instant entered as UTC.
- [Telugu weekday timing example](https://telugucalendar.org/video/2025/vijayawada/january-14.php)
  and [nakshatra ghati convention](https://globalpanchang.com/varjyam?lang=en).
  The Tuesday night Durmuhurtham uses the seventh night segment. The
  Wednesday Abhijit window is omitted under the adopted weekday convention.
  Brahma is the second-to-last segment of the preceding night. Star windows
  can occur twice or be absent between two local sunrises.

## Observance rules

| Observance | Rule |
| --- | --- |
| Ugadi | Regular Chaitram Shukla Padyami at sunrise. |
| Sri Rama Navami | Chaitram Shukla Navami during the middle fifth of daylight. |
| Vinayaka Chavithi | Bhadrapadam Shukla Chavithi during the middle fifth of daylight. |
| Dasara | Aswayujam Shukla Dashami during the fourth fifth of daylight. |
| Deepavali | Aswayujam Krishna Amavasya during the first fifth of night. |
| Maha Shivaratri | Magham Krishna Chaturdashi in the middle night segment. |
| Krishna Janmashtami | Sravanam Krishna Ashtami in the middle night segment for Smarta. A separate sunrise-based observance is labeled explicitly. |
| Makara Sankranti | Sidereal solar ingress into Makara. An ingress after sunset is observed on the next sunrise day. |
| Ekadashi | Shukla and Krishna Ekadashi at sunrise, with labels for Toli, Prabodhini and solar Dhanus Vaikuntha Ekadashi. |

When a tithi overlaps more than one ritual window, select the strongest
overlap, with the earlier day winning a tie. A skipped ritual window falls
back to the greatest overlap with the sunrise day. This is the app's
documented observance convention. Temple- or lineage-specific exceptions,
such as Vaishnava arunodaya/dashami rules, Rohini tie-breaks, and variant
nighttime Sankranti cutoffs, are outside these rules. The displayed
sunrise-based Krishna Ashtami label makes no claim to those exceptions.
The app marks a skipped month by name. It does not resolve lineage-specific
festival substitutions during a Kshaya lunation or special Adhika Chaitra
observances.

## Reference checks

- [Hyderabad, January 14, 2025](https://tithi.spiritualmarg.com/panchang/hyderabad/2025-01-14) and [Telugu daily sheet](https://telugu.panchangam.org/dailypanchangam.php?date=2025-01-14).
- [Vijayawada, January 14, 2025](https://telugucalendar.org/video/2025/vijayawada/january-14.php), [January 14 multi-city table including Tirupati](https://vedangam.org/calendar/2025/january/14), and [Anantapur solar ingress reference](https://tithika.com/en/vikram-samvat/festivals/makar-sankranti/2025/anantapur).
- [Vijayawada, March 30, 2025](https://telugucalendar.org/video/2025/vijayawada/march-30.php), [Ugadi in Tirupati](https://www.mypanchang.com/ugadi/2025/tirupati), and [July 18, 2023 Telugu Adhika month](https://www.drikpanchang.com/telugu/panchanga/telugu-day-panchanga.html?date=18%2F07%2F2023&lang=en).
- [2025 Telugu observances](https://vedangam.org/telugu/calendar/2025) and [Telangana holiday list showing a separate Krishna Ashtami observance](https://www.datocms-assets.com/40521/1731987486-telangana-holidays-list-of-2025.pdf#page=2).

Tests also check the calculated January 1983 two-ingress lunation, compare
sector labels on either side of transitions, and verify equivalent
birth inputs in IST and UTC. Run `poetry run pytest qr_maker/test_panchangam.py -q`.
