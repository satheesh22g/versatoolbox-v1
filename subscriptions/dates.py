from datetime import date, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.utils import timezone


def local_today(request):
    try:
        zone = ZoneInfo(request.session.get('subscription_timezone', ''))
    except (ZoneInfoNotFoundError, ValueError):
        zone = timezone.get_default_timezone()
    return timezone.localdate(timezone=zone)


def month_start(day):
    return day.replace(day=1)


def shift_month(day, offset):
    year, month = divmod(day.year * 12 + day.month - 1 + offset, 12)
    return date(year, month + 1, 1)


def countdown(due, today):
    delta = (due - today).days
    if delta < 0:
        return f'Overdue by {-delta} day' + ('s' if delta != -1 else ''), 'late'
    if delta == 0:
        return 'Due today', 'late'
    if delta == 1:
        return 'Due tomorrow', 'soon'
    return f'{delta} days remaining', 'soon' if delta <= 3 else 'normal'


def presentation(item, today):
    from .services import next_due

    label, urgency = countdown(item.next_due, today)
    previous = max(item.start_date, next_due(item, item.next_due, -1))
    progress = max(0, min(100, round(100 * (today - previous).days /
                                   max(1, (item.next_due - previous).days))))
    trial = (item.trial_end - today).days if item.trial_end else None
    return {'item': item, 'label': label, 'urgency': urgency, 'progress': progress,
            'trial': ('Trial ends today' if trial == 0 else f'Trial ends in {trial} day' +
                      ('s' if trial != 1 else '')) if trial is not None and trial >= 0 else ''}
