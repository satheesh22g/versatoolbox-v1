from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from subscriptions.models import Payment, PriceChange, Subscription
from subscriptions.services import advance

DEMO = (
    ('netflix', 'Netflix', 649, 'INR', 'monthly', 'entertainment', 0, 'active', 3),
    ('spotify', 'Spotify', 119, 'INR', 'monthly', 'music', 1, 'active', 3),
    ('google', 'Google One', 130, 'INR', 'monthly', 'cloud', 3, 'active', 7),
    ('internet', 'Internet', 599, 'INR', 'monthly', 'utilities', 7, 'active', 7),
    ('prime', 'Amazon Prime', 1499, 'INR', 'yearly', 'entertainment', 18, 'active', None),
    ('copilot', 'GitHub Copilot', 10, 'USD', 'monthly', 'software', 5, 'active', 7),
    ('mobile', 'Mobile Recharge', 299, 'INR', 'custom', 'telecom', -2, 'active', 1),
    ('office', 'Microsoft 365', 489, 'INR', 'monthly', 'productivity', 12, 'active', None),
    ('paused', 'Music Plus', 199, 'INR', 'monthly', 'music', 3, 'paused', 3),
    ('trial', 'Design Cloud trial', 399, 'INR', 'monthly', 'software', 4, 'active', 3),
)


class Command(BaseCommand):
    help = 'Populate an isolated local database with clearly marked subscription demo records.'

    def add_arguments(self, parser):
        target = parser.add_mutually_exclusive_group(required=True)
        target.add_argument('--user')
        target.add_argument('--demo-user', action='store_true')
        parser.add_argument('--dry-run', action='store_true')
        parser.add_argument('--replace-demo', action='store_true')
        parser.add_argument('--confirm', action='store_true')

    def handle(self, *args, **options):
        db = settings.DATABASES['default']
        if db['ENGINE'] != 'django.db.backends.sqlite3' or (
            db['NAME'] != ':memory:' and Path(db['NAME']).resolve() == (settings.BASE_DIR / 'db.sqlite3').resolve()
        ):
            raise CommandError('Use an isolated local SQLite database for demo data.')
        if options['replace_demo'] and not options['confirm']:
            raise CommandError('Replacing demo records requires --confirm.')
        users = get_user_model().objects
        username = options['user'] or 'subscription-demo'
        user = users.filter(username=username).first()
        if not user and not options['demo_user']:
            raise CommandError('Select an existing username or use --demo-user.')
        if options['dry_run']:
            self.stdout.write(f'Would seed {len(DEMO)} demo subscriptions for {username}.')
            return
        with transaction.atomic():
            if not user:
                user = users.create_user(username=username, email='subscription-demo@example.invalid')
            if options['replace_demo']:
                Subscription.objects.filter(user=user, demo_key__in=[item[0] for item in DEMO]).delete()
            self.seed(user, timezone.localdate())
        self.stdout.write(self.style.SUCCESS(f'Demo subscriptions ready for {username}.'))

    def seed(self, user, today):
        for key, name, amount, currency, cycle, category, offset, status, lead in DEMO:
            due = today + timedelta(days=offset)
            subscription, created = Subscription.objects.get_or_create(user=user, demo_key=key, defaults={
                'name': name, 'amount': Decimal(amount), 'currency': currency, 'cycle': cycle,
                'category': category, 'next_due': due, 'anchor_day': due.day, 'status': status,
                'reminder_days': lead, 'start_date': today - timedelta(days=750),
                'trial_end': today + timedelta(days=3) if key == 'trial' else None,
                'automatic': key not in ('mobile', 'internet'),
            })
            if not created or key in ('paused', 'trial'):
                continue
            if key == 'netflix':
                PriceChange.objects.create(subscription=subscription, changed_on=today - timedelta(days=90),
                                            previous_amount=599, previous_currency=currency,
                                            amount=amount, currency=currency)
            previous = due
            for index in range(7 if cycle != 'yearly' else 2):
                previous = advance(previous, cycle, due.day, direction=-1)
                Payment.objects.create(subscription=subscription, expected=previous, paid_on=previous,
                                       amount=Decimal(amount - 50 if key == 'netflix' and index > 2 else amount),
                                       currency=currency)
