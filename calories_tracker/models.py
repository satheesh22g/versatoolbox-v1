from django.db import models
from django.conf import settings
from django.utils import timezone


class Food(models.Model):
    id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=100)
    carbs = models.FloatField()
    protein = models.FloatField()
    fats = models.FloatField()
    calories = models.IntegerField()
    source = models.CharField(max_length=255, blank=True)
    reference_grams = models.DecimalField(max_digits=9, decimal_places=3, null=True, blank=True)
    portion_grams = models.JSONField(default=dict, blank=True)
    nutrients = models.JSONField(default=dict, blank=True)
    preparation = models.CharField(max_length=40, blank=True)
    aliases = models.CharField(max_length=255, blank=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE,
                              related_name='custom_foods')

    def __str__(self):
        return self.name
    
class Consume(models.Model):
    id = models.AutoField(primary_key=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    food_consumed = models.ForeignKey(Food, on_delete=models.CASCADE)
    quantity = models.FloatField(default=1.0)
    date = models.DateField(default=timezone.localdate)
    meal = models.CharField(max_length=12, blank=True)
    unit = models.CharField(max_length=12, default='serving')
    snapshot = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return f"{self.user.username} consumed {self.food_consumed.name} on {self.date}"


class NutritionTarget(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    calories = models.PositiveIntegerField(null=True, blank=True)
    protein = models.PositiveIntegerField(null=True, blank=True)
    carbs = models.PositiveIntegerField(null=True, blank=True)
    fats = models.PositiveIntegerField(null=True, blank=True)
    water_ml = models.PositiveIntegerField(null=True, blank=True)


class WaterEntry(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    date = models.DateField()
    millilitres = models.PositiveIntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=['user', 'date'], name='nutrition_one_water_total_day')]
