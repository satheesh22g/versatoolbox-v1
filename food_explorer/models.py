import uuid
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models

KINDS = [(v, label) for v,label in (
    ('restaurant','Restaurant'),('cafe','Café'),('hotel','Hotel dining'),('fast_food','Fast food'),
    ('tiffin','Tiffin centre'),('mess','Mess'),('dhaba','Dhaba'),('food_court','Food court'),
    ('street_food','Street food'),('other','Other'))]
RANGE = [MinValueValidator(1),MaxValueValidator(5)]


class Restaurant(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending','Pending'
        ACTIVE = 'active','Active'
        CLOSED = 'closed','Closed'
        MERGED = 'merged','Merged'

    id = models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    name = models.CharField(max_length=120)
    address = models.CharField(max_length=240,blank=True)
    latitude = models.DecimalField(max_digits=9,decimal_places=6,null=True,validators=[MinValueValidator(-90),MaxValueValidator(90)])
    longitude = models.DecimalField(max_digits=9,decimal_places=6,null=True,validators=[MinValueValidator(-180),MaxValueValidator(180)])
    category = models.CharField(max_length=20,choices=KINDS)
    source = models.CharField(max_length=12,choices=[('community','Community'),('osm','OpenStreetMap'),('demo','Fictional demo'),('google','Google Maps')])
    external_id = models.CharField(max_length=255,null=True,blank=True)
    attribution = models.CharField(max_length=220,blank=True)
    status = models.CharField(max_length=10,choices=Status.choices,default=Status.PENDING)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL,null=True,blank=True,on_delete=models.SET_NULL)
    merged_into = models.ForeignKey('self',null=True,blank=True,on_delete=models.PROTECT)
    map_url = models.URLField(blank=True)
    notes = models.TextField(blank=True,max_length=500)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=['source','status','latitude','longitude'])]
        constraints = [models.UniqueConstraint(fields=['source','external_id'],name='food_unique_source_identity')]

    def __str__(self):
        return self.name


class Rating(models.Model):
    restaurant = models.ForeignKey(Restaurant,on_delete=models.CASCADE,related_name='ratings')
    user = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    quality = models.PositiveSmallIntegerField(validators=RANGE)
    hygiene = models.PositiveSmallIntegerField(validators=RANGE)
    value = models.PositiveSmallIntegerField(validators=RANGE)
    spending = models.DecimalField(max_digits=8,decimal_places=2,null=True,blank=True,
                                   validators=[MinValueValidator(1),MaxValueValidator(10000)])
    dish = models.CharField(max_length=100,blank=True)
    again = models.BooleanField(null=True,blank=True)
    visible = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=['restaurant','visible','updated_at'])]
        constraints = [models.UniqueConstraint(fields=['restaurant','user'],name='food_one_rating_per_person'),
            models.CheckConstraint(condition=models.Q(quality__range=(1,5),hygiene__range=(1,5),value__range=(1,5)),
                                   name='food_dimension_range')]


class Revision(models.Model):
    rating = models.ForeignKey(Rating,on_delete=models.CASCADE,related_name='revisions')
    prior = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)


class Saved(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    restaurant = models.ForeignKey(Restaurant,on_delete=models.CASCADE)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['user','restaurant'],name='food_saved_once')]


class Report(models.Model):
    restaurant = models.ForeignKey(Restaurant,on_delete=models.CASCADE)
    rating = models.ForeignKey(Rating,on_delete=models.CASCADE,null=True,blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    reason = models.CharField(max_length=320)
    resolved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['user','restaurant'],name='food_one_open_report',
                                               condition=models.Q(resolved=False, rating__isnull=True)),
                       models.UniqueConstraint(fields=['user','rating'],name='food_one_open_rating_report',
                                               condition=models.Q(resolved=False,rating__isnull=False))]


class DiningReceipt(models.Model):
    id = models.UUIDField(primary_key=True, editable=False)
    restaurant = models.ForeignKey(Restaurant,on_delete=models.PROTECT)
    user = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    expense = models.OneToOneField('expense_tracker.Expense',null=True,on_delete=models.SET_NULL)


class PlacesUsage(models.Model):
    day = models.DateField(db_index=True)
    bucket = models.CharField(max_length=64)
    count = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['day', 'bucket'], name='food_places_daily_bucket')]


class PlacesLease(models.Model):
    fingerprint = models.CharField(max_length=64, primary_key=True)
    expires_at = models.DateTimeField(db_index=True)
