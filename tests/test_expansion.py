from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.exceptions import ValidationError
from django.utils import timezone

from calories_tracker.models import Consume, Food
from calories_tracker.nutrition import portion_snapshot, sum_snapshots
from expense_tracker.models import Budget, Expense
from mealrecipes.models import Recipe, RecipeIngredient


def user(name):
    return get_user_model().objects.create_user(name, email=f'{name}@example.test')


@pytest.mark.django_db
def test_money_manager_separates_currencies_and_owner(client):
    owner, other = user('finance-owner'), user('finance-other')
    today = timezone.localdate()
    for account, currency, kind, amount in [
        (owner, 'INR', 'income', '200.30'), (owner, 'INR', 'expense', '50.20'),
        (owner, 'USD', 'expense', '10'), (other, 'INR', 'expense', '500'),
    ]:
        Expense.objects.create(user=account, currency=currency, kind=kind, amount=amount,
                               date=today, category='Food', description='Test')
    other_expense = Expense.objects.get(user=other)
    client.force_login(owner)
    response = client.get('/expenses/')
    assert response.context['summary']['net'] == Decimal('150.10')
    assert client.get(f'/expenses/{other_expense.pk}/edit/').status_code == 404
    assert client.post('/expenses/budget/', {
        'month': today, 'currency': 'INR', 'category': 'Food', 'limit': 100,
    }).status_code == 302
    budget = Budget.objects.get(user=owner)
    assert budget.month.day == 1
    assert client.get('/expenses/?q=unmatched').context['budgets'][0].spent == Decimal('50.20')


@pytest.mark.django_db
def test_csv_import_is_all_or_nothing(client):
    owner = user('csv-owner')
    client.force_login(owner)
    header = b'date,amount,category,description\n'
    url = '/expenses/import/'
    payload = header + b'2026-12-01,12.30,Food,Lunch\n2026-12-01,no,Food,Bad\n'
    assert client.post(url, {'file': SimpleUploadedFile('data.csv', payload)}).status_code == 200
    assert not Expense.objects.filter(user=owner).exists()
    response = client.post(url, {'file': SimpleUploadedFile('data.csv', header + b'2026-12-01,12.30,Food,Lunch\n')})
    assert response.status_code == 302
    assert Expense.objects.get(user=owner).amount == Decimal('12.30')


@pytest.mark.django_db
def test_recipe_scaling_logs_frozen_nutrition_and_preserves_unknowns(client):
    owner = user('recipe-owner')
    food = Food.objects.create(name='Test food', calories=100, protein=10, carbs=20, fats=3,
                               reference_grams=100, portion_grams={'piece': 25}, source='Test fixture')
    recipe = Recipe.objects.create(owner=owner, name='Test recipe', servings=2)
    RecipeIngredient.objects.create(recipe=recipe, food=food, quantity=4, unit='piece')
    with pytest.raises(ValidationError):
        portion_snapshot(food, 1, 'cup')
    client.force_login(owner)
    response = client.post(f'/recipes/{recipe.pk}/', {'servings': 1, 'meal': 'lunch'})
    assert response.status_code == 302
    entry = Consume.objects.get(user=owner)
    assert entry.snapshot['values']['calories'] == '50.000'
    assert entry.snapshot['values']['sodium'] is None
    food.calories = 300
    food.save(update_fields=['calories'])
    assert client.get('/calories/').context['total_calories'] == Decimal(50)
    assert sum_snapshots([entry.snapshot['values'], {'calories': None}])['calories']['complete'] is False
    client.force_login(user('recipe-other'))
    assert client.get(f'/recipes/{recipe.pk}/').status_code == 404


def test_document_studio_compares_passages_without_persisting_them(client):
    response = client.post('/convertor/compare-text/', {'text': 'Repeat', 'comparison': 'Repeat'})
    assert response.status_code == 200
    assert response.context['similarity'] == 100
    assert response['Cache-Control'] == 'private, no-store'


def test_monthly_recurrence_clamps_end_of_month():
    from datetime import date
    from expense_tracker.analytics import next_monthly_date

    assert next_monthly_date(date(2024, 1, 31), date(2024, 2, 3)) == date(2024, 2, 29)
    assert next_monthly_date(date(2025, 1, 31), date(2025, 3, 1)) == date(2025, 3, 31)


@pytest.mark.django_db
def test_savings_goals_and_water_are_private(client):
    from calories_tracker.models import WaterEntry
    from expense_tracker.models import SavingsGoal

    owner, other = user('planning-owner'), user('planning-other')
    client.force_login(owner)
    assert client.post('/expenses/goals/new/', {
        'name': 'Reserve', 'target': 100, 'saved': 25, 'currency': 'INR',
    }).status_code == 302
    goal = SavingsGoal.objects.get(user=owner)
    assert client.post('/calories/water/', {'millilitres': 600}).status_code == 302
    assert WaterEntry.objects.get(user=owner).millilitres == 600
    client.force_login(other)
    assert client.get(f'/expenses/goals/{goal.pk}/').status_code == 404
    assert client.get('/calories/').context['water_ml'] is None


def test_usda_import_preserves_absent_nutrients_and_declared_units():
    from calories_tracker.management.commands.import_usda_foods import reference_record

    values = [('208', 'kcal', 90), ('203', 'g', 4), ('205', 'g', 10), ('204', 'g', 2),
              ('307', 'g', 100)]
    source, fields = reference_record({
        'fdcId': 10001, 'dataType': 'Foundation', 'description': 'Synthetic reference',
        'foodNutrients': [{'nutrient': {'number': number, 'unitName': unit}, 'amount': amount}
                          for number, unit, amount in values],
    })
    assert source == 'USDA FoodData Central #10001'
    assert fields['reference_grams'] == 100
    assert 'sodium' not in fields['nutrients']

@pytest.mark.django_db
def test_nutrition_history_uses_owned_snapshots_and_date_range(client):
    from datetime import timedelta

    owner, other = user('history-owner'), user('history-other')
    food = Food.objects.create(name='History fixture', calories=100, protein=10, carbs=20, fats=3)
    Consume.objects.create(user=owner, food_consumed=food, snapshot={'values': {'calories': '40'}})
    Consume.objects.create(user=other, food_consumed=food, snapshot={'values': {'calories': '900'}})
    older = Consume.objects.create(user=owner, food_consumed=food, snapshot={'values': {'calories': '25'}})
    Consume.objects.filter(pk=older.pk).update(date=timezone.localdate() - timedelta(days=15))
    client.force_login(owner)
    week = client.get('/calories/history/')
    assert week.status_code == 200
    assert len(week.context['history']) == 1
    assert week.context['history'][0][2]['calories']['total'] == Decimal(40)
    assert week.context['history'][0][2]['fiber']['total'] is None
    assert len(client.get('/calories/history/?days=30').context['history']) == 2
