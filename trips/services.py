from collections import defaultdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal, ROUND_DOWN
from urllib.parse import parse_qs, urlencode, urlsplit
import re
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Prefetch
from django.utils import timezone

from expense_tracker.models import Expense

from .models import Activity, Booking, Note, Spending, TripAlert

MAPS = 'https://www.google.com/maps/'
NEARBY = ('Restaurants','Cafés','Tourist attractions','Hotels','Hospitals','Pharmacies','ATMs',
          'Petrol stations','Supermarkets','Parking','Public transport stations')
MODES = ('driving','walking','transit','bicycling')
CENT = Decimal('.01')


def map_link(kind, **params):
    return MAPS + kind + '/?' + urlencode({'api': 1, **params})


def map_place_id(record):
    try:
        link = urlsplit(getattr(record, 'map_url', ''))
    except ValueError:
        return ''
    if link.scheme != 'https' or link.netloc != 'www.google.com' or link.path != '/maps/search/':
        return ''
    value = parse_qs(link.query).get('query_place_id', [''])[0]
    return value if re.fullmatch(r'[A-Za-z0-9_-]{1,255}', value) else ''


def location(record):
    if not (record.coordinates or record.location or record.address) and map_place_id(record):
        return ''
    return record.coordinates or ', '.join(part for part in (record.location or record.title, record.address) if part)


def route_segments(stops, mode):
    # Mobile browsers support up to three intermediate stops. Transit has no waypoints.
    if mode not in MODES:
        mode = 'driving'
    limit = 2 if mode == 'transit' else 5
    links = []
    index = 0
    while index < len(stops) - 1:
        end = min(index + limit, len(stops))
        while end > index + 1:
            segment = stops[index:end]
            options = {'origin': segment[0], 'destination': segment[-1], 'travelmode': mode}
            if len(segment) > 2:
                options['waypoints'] = '|'.join(segment[1:-1])
            link = map_link('dir', **options)
            if len(link) <= 2048:
                links.append((index + 1, end, link))
                index = end - 1
                break
            end -= 1
        else:
            raise ValidationError(f'Stops {index + 1} and {index + 2} exceed the Maps URL limit. Shorten their addresses.')
    return links


def trip_today(trip):
    return timezone.localdate(timezone=ZoneInfo(trip.zone))


def shares_for(amount, names, mode, allocations):
    if not names:
        raise ValidationError('Select at least one participant.')
    if mode == 'equal':
        weights = [Decimal(1)] * len(names)
    else:
        try:
            weights = [Decimal(allocations[name]) for name in names]
        except (KeyError, ArithmeticError, TypeError) as error:
            raise ValidationError('Enter a numeric allocation for every selected participant.') from error
        if any(not x.is_finite() or x < 0 for x in weights):
            raise ValidationError('Allocations must be finite and nonnegative.')
        if mode == 'amount':
            if any(x != x.quantize(CENT) for x in weights) or sum(weights) != amount:
                raise ValidationError('Amounts must total the expense and use at most two decimal places.')
            return {name: str(value.quantize(CENT)) for name, value in zip(names, weights)}
        if mode != 'percent' or sum(weights) != 100:
            raise ValidationError('Percentages must total 100.')
    total_weight = sum(weights)
    raw = [amount * value / total_weight for value in weights]
    rounded = [value.quantize(CENT, rounding=ROUND_DOWN) for value in raw]
    order = sorted(range(len(raw)), key=lambda index: (rounded[index] - raw[index], index))
    cents = int((amount - sum(rounded)) / CENT)
    for index in order[:cents]:
        rounded[index] += CENT
    return {name: str(value) for name, value in zip(names, rounded)}


def settlements(expenses):
    balances = defaultdict(lambda: defaultdict(Decimal))
    for expense in expenses:
        if expense.actual and expense.payer and not expense.settled and expense.shares:
            bucket = balances[expense.currency]
            bucket[expense.payer] += expense.amount
            for name, value in expense.shares.items():
                bucket[name] -= Decimal(value)
    suggestions = []
    for currency, bucket in sorted(balances.items()):
        owes = [[name, -value] for name, value in sorted(bucket.items()) if value < 0]
        gets = [[name, value] for name, value in sorted(bucket.items()) if value > 0]
        left = right = 0
        while left < len(owes) and right < len(gets):
            amount = min(owes[left][1], gets[right][1])
            suggestions.append((currency, owes[left][0], gets[right][0], amount))
            owes[left][1] -= amount
            gets[right][1] -= amount
            left += owes[left][1] == 0
            right += gets[right][1] == 0
    return dict(balances), suggestions


def ledger_values(item):
    return {'amount': item.amount, 'currency': item.currency, 'date': item.date, 'kind': 'expense',
            'category': f'Travel · {item.get_category_display()}', 'description': f'Trip expense: {item.title}'}


@transaction.atomic
def ledger_action(item, owner, action):
    item = Spending.objects.select_for_update().get(pk=item.pk, trip__owner=owner)
    values = ledger_values(item)
    if action == 'link':
        if not item.actual:
            raise ValidationError('Only actual expenses can be recorded in Money Manager.')
        if not item.expense_id:
            item.expense = Expense.objects.create(user=owner, **values)
            item.save(update_fields=['expense'])
    elif action == 'unlink' and item.expense_id:
        expense = Expense.objects.select_for_update().get(pk=item.expense_id, user=owner)
        if any(getattr(expense, key) != value for key, value in values.items()) or any(
            (expense.notes, expense.account, expense.payment_method, expense.repeats_monthly)
        ):
            raise ValidationError('This linked expense was edited in Money Manager. Review those changes first.')
        expense.delete()


def event_times(record, zone):
    if isinstance(record, Booking):
        return record.starts.astimezone(UTC), (record.ends or record.starts + timedelta(hours=1)).astimezone(UTC)
    if record.start_time:
        start = datetime.combine(record.day, record.start_time, zone).astimezone(UTC)
        end = datetime.combine(record.day, record.end_time, zone).astimezone(UTC) if record.end_time else start + timedelta(hours=1)
        return start, end
    return record.day, record.day + timedelta(days=1)


def calendar_export(records, trip, *, include_notes=False):
    def escape(value):
        return str(value).replace('\\','\\\\').replace(';','\\;').replace(',','\\,').replace('\r\n','\n').replace('\r','\n').replace('\n','\\n')

    def fold(line):
        output, chunk = [], ''
        for char in line:
            if len((chunk + char).encode()) > 75:
                output.append(chunk)
                chunk = ' '
            chunk += char
        return '\r\n'.join(output + [chunk])

    lines = ['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//VersaToolbox//Trip Planner//EN','CALSCALE:GREGORIAN']
    for record in records:
        start, end = event_times(record, ZoneInfo(trip.zone))
        suffix, fmt = ('', '%Y%m%dT%H%M%SZ') if isinstance(start, datetime) else (';VALUE=DATE','%Y%m%d')
        lines.extend(['BEGIN:VEVENT',f'UID:trip-{trip.pk}-{record._meta.model_name}-{record.pk}@versatoolbox',
                      timezone.now().strftime('DTSTAMP:%Y%m%dT%H%M%SZ'), 'SUMMARY:'+escape(record.title),
                      f'DTSTART{suffix}:'+start.strftime(fmt), f'DTEND{suffix}:'+end.strftime(fmt),
                      'LOCATION:'+escape(record.location)])
        if include_notes and record.notes:
            lines.append('DESCRIPTION:'+escape(record.notes))
        lines.append('END:VEVENT')
    lines.append('END:VCALENDAR')
    return '\r\n'.join(map(fold, lines)) + '\r\n'


def calendar_link(record, trip):
    start, end = event_times(record, ZoneInfo(trip.zone))
    fmt = '%Y%m%dT%H%M%SZ' if isinstance(start, datetime) else '%Y%m%d'
    return 'https://calendar.google.com/calendar/render?' + urlencode({
        'action':'TEMPLATE', 'text':record.title, 'dates':start.strftime(fmt)+'/'+end.strftime(fmt),
        'location':record.location, 'ctz':trip.zone,
    })


def active_alerts(user):
    from subscriptions.reminders import materialize_unique

    active = []
    trips = user.trip_set.filter(archived=False).only('id','start','zone','departure_reminder').prefetch_related(
        Prefetch('booking_set', queryset=Booking.objects.filter(reminder_days__isnull=False)
                 .exclude(status__in=('cancelled','completed')).only(
                     'id','trip_id','starts','cancellation_deadline','reminder_days','title'),
                 to_attr='reminder_bookings'),
        Prefetch('activity_set', queryset=Activity.objects.filter(reminder_days__isnull=False,completed=False)
                 .only('id','trip_id','day','reminder_days','title'), to_attr='reminder_activities'),
        Prefetch('note_set', queryset=Note.objects.filter(reminder_days__isnull=False,due__isnull=False)
                 .only('id','trip_id','due','reminder_days','title'), to_attr='reminder_notes'),
    )
    for trip in trips:
        today = trip_today(trip)
        zone = ZoneInfo(trip.zone)
        entries = [('departure', trip.start, trip.departure_reminder, 'Departure')]
        for record in trip.reminder_bookings:
            entries.append((f'booking-{record.pk}', record.starts.astimezone(zone).date(), record.reminder_days, record.title))
            if record.cancellation_deadline:
                entries.append((f'cancel-{record.pk}', record.cancellation_deadline.astimezone(zone).date(),
                                record.reminder_days, 'Cancellation deadline: '+record.title))
        entries.extend((f'activity-{r.pk}', r.day, r.reminder_days, r.title)
                       for r in trip.reminder_activities)
        entries.extend((f'note-{r.pk}', r.due, r.reminder_days, r.title) for r in trip.reminder_notes)
        active.extend(TripAlert(trip=trip, key=key, occurrence=due, label=label[:140])
                      for key, due, lead, label in entries if due and lead is not None and
                      today - timedelta(days=1) <= due <= today + timedelta(days=lead))
    current = {(r.trip_id, r.key, r.occurrence): r.label for r in active}
    if not current:
        return []
    queryset = TripAlert.objects.filter(trip__owner=user, trip_id__in={r.trip_id for r in active})
    materialize_unique(queryset, active, ('trip_id','key','occurrence'))
    rows = []
    for row in queryset.filter(dismissed=False, occurrence__in={r.occurrence for r in active}).select_related('trip'):
        key = row.trip_id, row.key, row.occurrence
        if key in current:
            row.label = current[key]
            rows.append(row)
    return sorted(rows,key=lambda row: (row.occurrence, row.pk))
