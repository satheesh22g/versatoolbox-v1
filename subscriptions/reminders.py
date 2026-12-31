"""Request-time reminders. No background tasks or external delivery."""

from datetime import timedelta

from django.db import OperationalError, ProgrammingError
from django.db.models import F

from .models import Reminder, Subscription


def refresh_occurrences(candidates, today):
    """Materialize eligible occurrences once, relying on the unique model key."""
    queued = [
        Reminder(subscription_id=pk, occurrence=due)
        for pk, due, lead in candidates
        if due <= today + timedelta(days=lead)
    ]
    if queued:
        materialize_unique(Reminder.objects.filter(subscription_id__in=[r.subscription_id for r in queued]),
                           queued, ('subscription_id', 'occurrence'))


def materialize_unique(queryset, records, key_fields):
    existing = set(queryset.values_list(*key_fields))
    queryset.model.objects.bulk_create(
        [row for row in records if tuple(getattr(row, key) for key in key_fields) not in existing],
        ignore_conflicts=True,
    )


def current_reminders(user, today):
    candidates = Subscription.objects.filter(
        user=user, status=Subscription.Status.ACTIVE, reminder_days__isnull=False,
        next_due__lte=today + timedelta(days=7),
    ).values_list('pk', 'next_due', 'reminder_days')
    eligible = [(pk, due, lead) for pk, due, lead in candidates if due <= today + timedelta(days=lead)]
    refresh_occurrences(eligible, today)
    return Reminder.objects.filter(
        subscription__user=user, subscription__status=Subscription.Status.ACTIVE,
        subscription__reminder_days__isnull=False, occurrence=F('subscription__next_due'),
        dismissed=False, subscription_id__in=[pk for pk, _, _ in eligible],
    ).select_related('subscription').order_by('occurrence', 'pk')


def missing_subscription_schema(error):
    message = str(error).lower()
    return isinstance(error, (OperationalError, ProgrammingError)) and 'subscriptions_' in message and (
        'no such table' in message or 'does not exist' in message
    )
