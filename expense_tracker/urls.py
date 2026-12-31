# urls.py

from django.urls import path
from .views import expense_list, add_expense, delete_expense, export_expenses, import_expenses, manage_budget, savings_goal

urlpatterns = [
    path('expenses/goals/new/', savings_goal, name='savings_goal'),
    path('expenses/goals/<int:pk>/', savings_goal, name='edit_savings_goal'),
    path('expenses/import/', import_expenses, name='import_expenses'),
    path('expenses/<int:expense_id>/edit/', add_expense, name='edit_expense'),
    path('expenses/export/', export_expenses, name='export_expenses'),
    path('expenses/budget/', manage_budget, name='manage_budget'),
    path('expenses/', expense_list, name='expense_list'),
    path('add_expense/', add_expense, name='add_expense'),
    path('delete_expense/<int:expense_id>/', delete_expense, name='delete_expense'),
]



