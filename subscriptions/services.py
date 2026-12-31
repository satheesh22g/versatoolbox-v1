from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction

from expense_tracker.models import Expense

from .models import Payment, Subscription

MONTHS = {'monthly': 1, 'quarterly': 3, 'half_yearly': 6, 'yearly': 12}


def advance(due, cycle, anchor, interval=28, direction=1):
    if cycle in MONTHS:
        year, month = divmod(due.year * 12 + due.month - 1 + direction * MONTHS[cycle], 12)
        return date(year, month + 1, min(anchor, monthrange(year, month + 1)[1]))
    return due + timedelta(days=direction * (7 if cycle == 'weekly' else interval))


def next_due(subscription, due, direction=1):
    return advance(due, subscription.cycle, subscription.anchor_day, subscription.interval_days, direction)


def projected(subscription, start, end):
    due = subscription.next_due
    if due < start:
        cycle = subscription.cycle
        if cycle in MONTHS:
            calendar_distance = (start.year - due.year) * 12 + start.month - due.month
            step = calendar_distance // MONTHS[cycle]
            if step:
                due = advance(due, cycle, subscription.anchor_day, direction=step)
            if due < start:
                due = next_due(subscription, due)
        else:
            interval = 7 if cycle == 'weekly' else subscription.interval_days
            due += timedelta(days=((start - due).days + interval - 1) // interval * interval)
    while due < end:
        yield due
        due = next_due(subscription, due)


def monthly_cost(subscription):
    if subscription.cycle in MONTHS:
        return subscription.amount / MONTHS[subscription.cycle]
    count = Decimal(52) if subscription.cycle == 'weekly' else Decimal(365) / subscription.interval_days
    return subscription.amount * count / 12


@transaction.atomic
def confirm_payment(subscription, expected, paid_on, amount, record_expense):
    item = Subscription.objects.select_for_update().get(pk=subscription.pk, user=subscription.user)
    if item.status != Subscription.Status.ACTIVE or item.next_due != expected:
        raise ValidationError('This renewal has already changed. Open the latest payment before confirming.')
    payment, _ = Payment.objects.update_or_create(subscription=item, expected=expected, defaults={
        'paid_on': paid_on, 'amount': amount, 'currency': item.currency, 'voided': False,
    })
    if record_expense:
        payment.expense = Expense.objects.create(
            user=item.user, amount=amount, date=paid_on, category='Subscriptions',
            currency=item.currency, description=f'Subscription payment: {item.name}',
        )
        payment.save(update_fields=['expense'])
    item.next_due = next_due(item, expected)
    item.save(update_fields=['next_due'])
    return payment


@transaction.atomic
def correct_payment(payment):
    item = Subscription.objects.select_for_update().get(pk=payment.subscription_id)
    payment = item.payments.select_for_update().get(pk=payment.pk)
    if payment.voided or item.next_due != next_due(item, payment.expected) or item.payments.filter(
        expected__gt=payment.expected, voided=False
    ).exists():
        raise ValidationError('Only the latest payment can be reversed while its next renewal is unchanged.')
    if payment.expense_id:
        expense = Expense.objects.select_for_update().get(pk=payment.expense_id, user=item.user)
        if (expense.amount, expense.date, expense.currency, expense.kind, expense.category,
            expense.description, expense.account, expense.payment_method, expense.notes, expense.repeats_monthly) != (
            payment.amount, payment.paid_on, payment.currency, Expense.Kind.EXPENSE, 'Subscriptions',
            f'Subscription payment: {item.name}', '', '', '', False
        ):
            raise ValidationError('The linked Money Manager expense was edited. Review it before reversing payment.')
        expense.delete()
        payment.expense = None
    payment.voided = True
    payment.save(update_fields=['expense', 'voided'])
    item.next_due = payment.expected
    item.save(update_fields=['next_due'])
