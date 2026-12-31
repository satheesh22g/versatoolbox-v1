from django.conf import settings
from django.db import models

from expense_tracker.models import Expense


class Subscription(models.Model):
    class Cycle(models.TextChoices):
        WEEKLY = 'weekly', 'Weekly'
        MONTHLY = 'monthly', 'Monthly'
        QUARTERLY = 'quarterly', 'Quarterly'
        HALF_YEARLY = 'half_yearly', 'Half-yearly'
        YEARLY = 'yearly', 'Yearly'
        CUSTOM = 'custom', 'Custom interval'

    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        PAUSED = 'paused', 'Paused'
        CANCELLED = 'cancelled', 'Cancelled'
        ARCHIVED = 'archived', 'Archived'

    class Category(models.TextChoices):
        ENTERTAINMENT = 'entertainment', 'Entertainment'
        MUSIC = 'music', 'Music'
        CLOUD = 'cloud', 'Cloud storage'
        UTILITIES = 'utilities', 'Utilities'
        SOFTWARE = 'software', 'Software'
        TELECOM = 'telecom', 'Telecom'
        PRODUCTIVITY = 'productivity', 'Productivity'
        OTHER = 'other', 'Other'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
    category = models.CharField(max_length=16, choices=Category.choices, default=Category.OTHER)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, choices=Expense.Currency.choices, default=Expense.Currency.INR)
    cycle = models.CharField(max_length=12, choices=Cycle.choices, default=Cycle.MONTHLY)
    interval_days = models.PositiveSmallIntegerField(default=28)
    start_date = models.DateField()
    next_due = models.DateField()
    anchor_day = models.PositiveSmallIntegerField(default=1)
    automatic = models.BooleanField(default=True)
    payment_method = models.CharField(max_length=60, blank=True)
    website = models.URLField(blank=True)
    notes = models.TextField(blank=True, max_length=2000)
    trial_end = models.DateField(null=True, blank=True)
    reminder_days = models.PositiveSmallIntegerField(null=True, blank=True,
                                                    choices=((7, '7 days before'), (3, '3 days before'),
                                                             (1, '1 day before'), (0, 'On the due date')))
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    demo_key = models.CharField(max_length=36, null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=['user', 'status', 'next_due'])]
        constraints = [
            models.UniqueConstraint(fields=['user', 'demo_key'], name='subs_unique_demo_key'),
            models.CheckConstraint(condition=models.Q(amount__gt=0), name='subs_positive_amount'),
            models.CheckConstraint(condition=models.Q(interval_days__range=(1, 3660)), name='subs_custom_interval'),
            models.CheckConstraint(condition=models.Q(anchor_day__range=(1, 31)), name='subs_anchor_range'),
        ]

    def __str__(self):
        return self.name


class Payment(models.Model):
    subscription = models.ForeignKey(Subscription, on_delete=models.CASCADE, related_name='payments')
    expected = models.DateField()
    paid_on = models.DateField()
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, choices=Expense.Currency.choices)
    voided = models.BooleanField(default=False)
    expense = models.OneToOneField(Expense, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['subscription', 'expected'], name='subs_unique_payment_occurrence'),
            models.CheckConstraint(condition=models.Q(amount__gt=0), name='subs_positive_payment'),
        ]
        indexes = [models.Index(fields=['subscription', 'paid_on'])]


class Reminder(models.Model):
    subscription = models.ForeignKey(Subscription, on_delete=models.CASCADE, related_name='reminders')
    occurrence = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)
    read = models.BooleanField(default=False)
    dismissed = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['subscription', 'occurrence'], name='subs_unique_reminder_occurrence'),
        ]


class PriceChange(models.Model):
    subscription = models.ForeignKey(Subscription, on_delete=models.CASCADE, related_name='price_changes')
    changed_on = models.DateField()
    previous_amount = models.DecimalField(max_digits=10, decimal_places=2)
    previous_currency = models.CharField(max_length=3, choices=Expense.Currency.choices)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, choices=Expense.Currency.choices)
