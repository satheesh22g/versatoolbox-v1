from django.urls import path
from . import views

from . import studio_views

urlpatterns = [
    path('recipes/', studio_views.recipes, name='saved_recipes'),
    path('recipes/new/', studio_views.recipe_edit, name='recipe_create'),
    path('recipes/<int:pk>/', studio_views.recipe_detail, name='recipe_detail'),
    path('recipes/<int:pk>/edit/', studio_views.recipe_edit, name='recipe_edit'),
    path('generate_recipes/', views.generate_recipes, name='generate_recipes'),
]

