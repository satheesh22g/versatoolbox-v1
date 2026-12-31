from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from django.core.management import call_command

from expense_tracker.models import Expense

from .models import Payment, Reminder, Subscription
from .services import advance


def test_anchor_and_leap_year():
    due = advance(date(2024, 1, 31), 'monthly', 31)
    assert due == date(2024, 2, 29)
    assert advance(due, 'monthly', 31) == date(2024, 3, 31)
    assert advance(date(2024, 2, 29), 'yearly', 29) == date(2025, 2, 28)
    assert advance(date(2024, 1, 25), 'custom', 25, 28) == date(2024, 2, 22)


@pytest.fixture
def person(client, django_user_model, monkeypatch):
    user = django_user_model.objects.create_user(username='subscription-review', email='review@example.test')
    client.force_login(user)
    monkeypatch.setattr('django.utils.timezone.now', lambda: datetime(2025, 1, 31, 12, tzinfo=UTC))
    return user


def item(person, **kwargs):
    options = dict(name='Example Stream', amount=Decimal('100.25'), start_date=date(2024, 12, 31),
                   next_due=date(2025, 1, 31), anchor_day=31, reminder_days=3)
    return Subscription.objects.create(user=person, **(options | kwargs))


@pytest.mark.django_db
def test_add_edit_and_owner_scoped_status_transitions(client, person, django_user_model):
    payload = {'name': 'Example Stream', 'amount': '100.25', 'cycle': 'monthly', 'next_due': '2025-02-28',
               'start_date': '2025-01-01', 'category': 'music', 'currency': 'INR'}
    created = client.post('/subscriptions/new/', payload)
    assert created.status_code == 302
    sub = Subscription.objects.get(user=person)
    assert sub.anchor_day == 28
    assert client.post(f'/subscriptions/item/{sub.pk}/edit/', payload | {'name': 'Updated'}).status_code == 302
    assert Subscription.objects.get(pk=sub.pk).name == 'Updated'
    status = f'/subscriptions/item/{sub.pk}/status/'
    assert client.get(status).status_code == 405
    for value in ('paused', 'active', 'cancelled', 'archived'):
        assert client.post(status, {'status': value}).status_code == 302
        assert Subscription.objects.get(pk=sub.pk).status == value
    other = django_user_model.objects.create_user(username='other-person', email='other@example.test')
    client.force_login(other)
    assert client.get(created.url).status_code == 404
    assert client.post(status, {'status': 'active'}).status_code == 404


@pytest.mark.django_db
def test_payment_is_idempotent_and_can_reverse_linked_expense(client, person):
    sub = item(person)
    url = f'/subscriptions/item/{sub.pk}/pay/'
    payload = {'expected': '2025-01-31', 'paid_on': '2025-01-31', 'amount': '97.25', 'record_expense': 'on'}
    assert client.post(url, payload).status_code == 302
    assert client.post(url, payload).status_code == 200
    sub.refresh_from_db()
    assert sub.next_due == date(2025, 2, 28)
    payment = Payment.objects.get(subscription=sub)
    assert payment.amount == Decimal('97.25')
    assert payment.expense.currency == 'INR'
    assert Expense.objects.filter(user=person).count() == 1
    sub.amount = Decimal('130.00')
    sub.save()
    assert client.post(f'/subscriptions/payment/{payment.pk}/reverse/').status_code == 302
    payment.refresh_from_db()
    sub.refresh_from_db()
    assert payment.voided and payment.amount == Decimal('97.25')
    assert not Expense.objects.filter(user=person).exists()
    assert sub.next_due == date(2025, 1, 31)


@pytest.mark.django_db
def test_timeline_currency_boundary_and_reminder_deduplication(client, person):
    sub = item(person)
    item(person, name='Other currency', currency='USD')
    later = item(person, name='Later payment', next_due=date(2025, 2, 3))
    for _ in range(2):
        response = client.get('/subscriptions/?span=7')
        assert response.status_code == 200
        assert response.context['timeline'][1]['position'] == 4
        assert response.context['timeline_total'] == Decimal('200.50')
    assert Reminder.objects.filter(subscription=sub).count() == 1
    current = Reminder.objects.get(subscription=sub)
    assert client.post(f'/subscriptions/notification/{current.pk}/', {'action': 'dismiss'}).status_code == 302
    assert len(client.get('/subscriptions/alerts/').context['alerts']) == 2
    client.post(f'/subscriptions/item/{later.pk}/status/', {'status': 'paused'})
    assert len(client.get('/subscriptions/alerts/').context['alerts']) == 1
    assert client.get('/subscriptions/calendar/?month=2025-02-01').status_code == 200


@pytest.mark.django_db
def test_browser_timezone_changes_local_day(client, person, monkeypatch):
    monkeypatch.setattr('django.utils.timezone.now', lambda: datetime(2025, 1, 31, 20, tzinfo=UTC))
    assert client.post('/subscriptions/timezone/', {'timezone': 'Asia/Kolkata'}).json()['changed']
    assert client.get('/subscriptions/').context['today'] == date(2025, 2, 1)
    assert client.post('/subscriptions/timezone/', {'timezone': 'America/Los_Angeles'}).json()['changed']
    assert client.get('/subscriptions/').context['today'] == date(2025, 1, 31)
    assert client.post('/subscriptions/timezone/', {'timezone': 'invalid'}).status_code == 400


@pytest.mark.django_db
def test_demo_seed_is_explicit_and_idempotent(person):
    call_command('seed_subscriptions_demo', user=person.username, dry_run=True)
    assert not Subscription.objects.exists()
    call_command('seed_subscriptions_demo', user=person.username)
    call_command('seed_subscriptions_demo', user=person.username)
    assert Subscription.objects.filter(user=person, demo_key__isnull=False).count() == 10
    assert Payment.objects.filter(subscription__user=person).count() > 20
