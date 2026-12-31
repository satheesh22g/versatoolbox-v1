from datetime import UTC, date, datetime

import pytest
from django.urls import reverse
from django.utils import timezone

from calories_tracker.models import Consume, Food
from users.models import CustomUser


@pytest.mark.django_db
def test_diary_defaults_to_the_configured_local_day(monkeypatch):
    owner = CustomUser.objects.create_user(username='local-day', email='local-day@example.test')
    food = Food.objects.create(name='Test porridge', calories=120, carbs=20, protein=5, fats=2)
    monkeypatch.setattr(timezone, 'now', lambda: datetime(2025, 1, 14, 20, 0, tzinfo=UTC))
    with timezone.override('Asia/Kolkata'):
        assert Consume.objects.create(user=owner, food_consumed=food).date == date(2025, 1, 15)


@pytest.mark.django_db
def test_calorie_totals_include_consumed_quantity(client):
    user = CustomUser.objects.create_user(username='calorie-user', password='safe-test-password')
    food = Food.objects.create(name='Oats', carbs=20, protein=5, fats=2, calories=100)
    Consume.objects.create(user=user, food_consumed=food, quantity=2)
    Consume.objects.create(user=user, food_consumed=food, quantity=0.5)
    client.force_login(user)

    response = client.get(reverse('c_index'))

    assert response.status_code == 200
    assert response.context['total_carbs'] == 50
    assert response.context['total_protein'] == 12.5
    assert response.context['total_fats'] == 5
    assert response.context['total_calories'] == 250


@pytest.mark.django_db
def test_calorie_delete_requires_post_and_owner(client):
    owner = CustomUser.objects.create_user(
        username='calorie-owner', email='calorie-owner@example.com', password='safe-test-password'
    )
    other = CustomUser.objects.create_user(
        username='calorie-other', email='calorie-other@example.com', password='safe-test-password'
    )
    food = Food.objects.create(name='Apple', carbs=25, protein=1, fats=0.3, calories=95)
    consume = Consume.objects.create(user=owner, food_consumed=food)
    url = reverse('delete', args=(consume.pk,))
    client.force_login(other)

    assert client.get(url).status_code == 405
    assert client.post(url).status_code == 404
    assert Consume.objects.filter(pk=consume.pk).exists()

    client.force_login(owner)
    assert client.post(url).status_code == 302
    assert not Consume.objects.filter(pk=consume.pk).exists()


@pytest.mark.django_db
def test_nutrition_search_preview_and_save_are_user_scoped(client):
    owner = CustomUser.objects.create_user(username='diary-owner', email='diary@example.test')
    other = CustomUser.objects.create_user(username='other', email='other-diary@example.test')
    food = Food.objects.create(name='Test porridge', owner=owner, calories=120, carbs=20, protein=5, fats=2)
    private_food = Food.objects.create(name='Private porridge', owner=other, calories=100, carbs=15, protein=4, fats=2)
    client.force_login(owner)
    url = reverse('c_index')

    empty = client.get(url)
    assert empty.context['totals']['calories']['total'] == 0
    assert b'No food logged for this day' in empty.content

    matches = client.get(url, {'q': 'porridge'})
    assert list(matches.context['foods']) == [food]
    assert client.get(url, {'food': private_food.pk}).status_code == 404

    payload = {'food_consumed': food.pk, 'quantity': '2', 'unit': 'serving', 'meal': 'breakfast'}
    preview = client.post(url, {**payload, 'action': 'preview'})
    assert preview.status_code == 200
    assert not Consume.objects.filter(user=owner).exists()
    assert client.post(url, {**payload, 'action': 'save'}).status_code == 302

    diary = client.get(url)
    assert diary.context['totals']['calories']['total'] == 240
    assert diary.context['totals']['sodium']['total'] is None
    assert b'Breakfast' in diary.content
    history = client.get(reverse('nutrition_history'), {'days': 30})
    assert len(history.context['series']) == 30
    assert history.context['series'][-1]['value']['total'] == 240
