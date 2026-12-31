
# calorie_tracker/urls.py
from django.urls import path
from . import views

urlpatterns = [
    path('calories/history/', views.nutrition_history, name='nutrition_history'),
    path('calories/targets/', views.nutrition_targets, name='nutrition_targets'),
    path('calories/water/', views.log_water, name='log_water'),
    path('calories/custom-food/', views.custom_food, name='custom_food'),
    path('calories/log/<int:id>/edit/', views.edit_consume, name='edit_consume'),
        path('calories/', views.c_index, name="c_index"),
        path('delete/<int:id>/', views.delete_consume, name="delete"),
]


