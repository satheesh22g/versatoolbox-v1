from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from expense_tracker.models import Expense

CURRENCIES = Expense.Currency.choices
CATEGORIES = [(key, key.title()) for key in ('transport', 'accommodation', 'food', 'activities', 'shopping', 'other')]
ACTIVITIES = CATEGORIES + [(key, key.title()) for key in ('sightseeing', 'entertainment', 'outdoor', 'rest', 'custom')]
BOOKINGS = [(key, label) for key, label in (('flight','Flight'), ('train','Train'), ('bus','Bus'),
            ('hotel','Hotel'), ('rental','Rental vehicle'), ('activity','Activity reservation'), ('other','Other'))]
STATES = [(key, key.title()) for key in ('planned', 'pending', 'confirmed', 'cancelled', 'completed')]
LEADS = [(value, f'{value} days before' if value > 1 else '1 day before' if value else 'On the day')
         for value in (7, 3, 1, 0)]


class Trip(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
    destination = models.CharField(max_length=120)
    other_destinations = models.CharField(max_length=240, blank=True)
    start = models.DateField()
    end = models.DateField()
    travelers = models.CharField(max_length=320, help_text='Separate traveler nicknames with commas.')
    budget = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    currency = models.CharField(max_length=3, choices=CURRENCIES, default='INR')
    zone = models.CharField(max_length=80, default='Asia/Kolkata')
    description = models.TextField(blank=True, max_length=1500)
    archived = models.BooleanField(default=False)
    demo_key = models.CharField(max_length=24, null=True, blank=True)
    departure_reminder = models.PositiveSmallIntegerField(choices=LEADS, null=True, blank=True)

    class Meta:
        ordering = ('start', 'pk')
        constraints = [models.UniqueConstraint(fields=['owner', 'demo_key'], name='trip_unique_demo')]

    @property
    def participants(self):
        return list(dict.fromkeys(name.strip() for name in self.travelers.split(',') if name.strip()))

    @property
    def days(self):
        return (self.end - self.start).days + 1


class TripRecord(models.Model):
    trip = models.ForeignKey(Trip, on_delete=models.CASCADE)
    title = models.CharField(max_length=120)

    class Meta:
        abstract = True


class LocationRecord(TripRecord):
    location = models.CharField(max_length=160, blank=True)
    address = models.CharField(max_length=240, blank=True)
    coordinates = models.CharField(max_length=60, blank=True, help_text='Latitude, longitude')
    map_url = models.URLField(blank=True)
    notes = models.TextField(blank=True, max_length=1500)
    estimated = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])

    class Meta:
        abstract = True


class Activity(LocationRecord):
    day = models.DateField()
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    category = models.CharField(max_length=20, choices=ACTIVITIES, default='sightseeing')
    booking_reference = models.CharField(max_length=80, blank=True)
    completed = models.BooleanField(default=False)
    position = models.PositiveIntegerField(default=0)
    reminder_days = models.PositiveSmallIntegerField(choices=LEADS, null=True, blank=True)

    class Meta:
        ordering = ('day', 'position', 'start_time', 'pk')
        indexes = [models.Index(fields=['trip', 'day', 'position'])]


class Place(LocationRecord):
    category = models.CharField(max_length=20, choices=ACTIVITIES, default='sightseeing')
    priority = models.CharField(max_length=12, choices=[(x, x.title()) for x in ('low','normal','high')], default='normal')
    visited = models.BooleanField(default=False)


class Booking(TripRecord):
    provider = models.CharField(max_length=100, blank=True)
    kind = models.CharField(max_length=12, choices=BOOKINGS, default='other')
    reference = models.CharField(max_length=80, blank=True)
    starts = models.DateTimeField()
    ends = models.DateTimeField(null=True, blank=True)
    location = models.CharField(max_length=160, blank=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    currency = models.CharField(max_length=3, choices=CURRENCIES, default='INR')
    payment_status = models.CharField(max_length=12, choices=[(x, x.title()) for x in ('unpaid','deposit','paid')], default='unpaid')
    status = models.CharField(max_length=12, choices=STATES, default='planned')
    cancellation_deadline = models.DateTimeField(null=True, blank=True)
    website = models.URLField(blank=True)
    notes = models.TextField(blank=True, max_length=1500)
    reminder_days = models.PositiveSmallIntegerField(choices=LEADS, null=True, blank=True)

    class Meta:
        ordering = ('starts', 'pk')


class Packing(TripRecord):
    category = models.CharField(max_length=50, default='Essentials')
    quantity = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1)])
    packed = models.BooleanField(default=False)

    class Meta:
        ordering = ('category', 'title')
        constraints = [models.UniqueConstraint(fields=['trip','category','title'], name='trip_unique_packing')]


class Note(TripRecord):
    body = models.TextField(max_length=3000)
    due = models.DateField(null=True, blank=True)
    reminder_days = models.PositiveSmallIntegerField(choices=LEADS, null=True, blank=True)


class Allocation(models.Model):
    trip = models.ForeignKey(Trip, on_delete=models.CASCADE)
    category = models.CharField(max_length=15, choices=CATEGORIES)
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])

    class Meta:
        constraints = [models.UniqueConstraint(fields=['trip','category'], name='trip_unique_allocation')]


class Spending(TripRecord):
    date = models.DateField()
    category = models.CharField(max_length=15, choices=CATEGORIES)
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0.01)])
    currency = models.CharField(max_length=3, choices=CURRENCIES)
    actual = models.BooleanField(default=False)
    booking = models.OneToOneField(Booking, null=True, blank=True, on_delete=models.SET_NULL)
    payer = models.CharField(max_length=60, blank=True)
    shares = models.JSONField(default=dict, blank=True)
    settled = models.BooleanField(default=False)
    expense = models.OneToOneField(Expense, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ('-date', '-pk')


class TripAlert(models.Model):
    trip = models.ForeignKey(Trip, on_delete=models.CASCADE)
    key = models.CharField(max_length=48)
    occurrence = models.DateField()
    label = models.CharField(max_length=140)
    read = models.BooleanField(default=False)
    dismissed = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['trip','key','occurrence'], name='trip_unique_alert')]
