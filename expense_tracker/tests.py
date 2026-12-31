import pytest
from django.urls import reverse

from expense_tracker.models import Expense
from users.models import CustomUser


@pytest.mark.django_db
def test_expense_delete_requires_post_and_owner(client):
    owner = CustomUser.objects.create_user(
        username='expense-owner', email='expense-owner@example.com', password='safe-test-password'
    )
    other = CustomUser.objects.create_user(
        username='expense-other', email='expense-other@example.com', password='safe-test-password'
    )
    expense = Expense.objects.create(
        user=owner,
        amount='12.50',
        date='2025-01-01',
        category='Food',
        description='Lunch',
    )
    url = reverse('delete_expense', args=(expense.pk,))
    client.force_login(other)

    assert client.get(url).status_code == 405
    assert client.post(url).status_code == 404
    assert Expense.objects.filter(pk=expense.pk).exists()

    client.force_login(owner)
    response = client.post(url)
    assert response.status_code == 200
    assert response.json()['redirect_url'] == reverse('expense_list')
    assert not Expense.objects.filter(pk=expense.pk).exists()
