from django.conf import settings
from django.db import models


class Expense(models.Model):
    class Kind(models.TextChoices):
        EXPENSE = 'expense', 'Expense'
        INCOME = 'income', 'Income'

    class Currency(models.TextChoices):
        INR = 'INR', 'INR'
        USD = 'USD', 'USD'
        EUR = 'EUR', 'EUR'
        GBP = 'GBP', 'GBP'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    date = models.DateField()
    category = models.CharField(max_length=255)
    description = models.TextField()
    kind = models.CharField(max_length=7, choices=Kind.choices, default=Kind.EXPENSE)
    currency = models.CharField(max_length=3, choices=Currency.choices, default=Currency.INR)
    account = models.CharField(max_length=100, blank=True)
    payment_method = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)
    repeats_monthly = models.BooleanField(default=False)


class Budget(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    month = models.DateField()
    currency = models.CharField(max_length=3, choices=Expense.Currency.choices, default=Expense.Currency.INR)
    category = models.CharField(max_length=255, blank=True)
    limit = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['user', 'month', 'currency', 'category'],
                                               name='expense_budget_month_category')]


class SavingsGoal(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=120)
    currency = models.CharField(max_length=3, choices=Expense.Currency.choices, default=Expense.Currency.INR)
    target = models.DecimalField(max_digits=10, decimal_places=2)
    saved = models.DecimalField(max_digits=10, decimal_places=2, default=0)
