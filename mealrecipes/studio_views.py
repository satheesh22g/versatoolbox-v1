
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from calories_tracker.models import Consume, Food
from .models import Recipe
from .nutrition import scale_recipe
from .studio_forms import CustomRecipeForm, IngredientSet


@login_required
def recipes(request):
    term = request.GET.get('q', '').strip()[:100]
    rows = Recipe.objects.filter(owner=request.user)
    if term:
        rows = rows.filter(Q(name__icontains=term) | Q(cuisine__icontains=term))
    if request.GET.get('vegetarian'):
        rows = rows.filter(vegetarian=True)
    return render(request, 'saved-recipes.html', {'recipes': rows.order_by('name')[:100], 'term': term})


@login_required
def recipe_edit(request, pk=None):
    instance = get_object_or_404(Recipe, owner=request.user, pk=pk) if pk else Recipe(owner=request.user)
    data = request.POST if request.method == 'POST' else None
    form = CustomRecipeForm(data, instance=instance)
    foods = Food.objects.filter(Q(owner=request.user) | Q(owner__isnull=True)).order_by('name')
    ingredients = IngredientSet(data, instance=instance, form_kwargs={'available_foods': foods})
    if form.is_valid() and ingredients.is_valid():
        from calories_tracker.nutrition import portion_snapshot

        valid = True
        for item in ingredients.forms:
            fields = item.cleaned_data
            if not fields or fields.get('DELETE'):
                continue
            try:
                portion_snapshot(fields['food'], fields['quantity'], fields['unit'])
            except ValidationError as error:
                item.add_error('unit', error)
                valid = False
        if valid:
            with transaction.atomic():
                form.save()
                ingredients.save()
            return redirect('recipe_detail', pk=instance.pk)
    return render(request, 'edit-recipe.html', {'form': form, 'ingredients': ingredients})


@login_required
def recipe_detail(request, pk):
    recipe = get_object_or_404(Recipe, owner=request.user, pk=pk)
    raw = request.POST.get('servings') if request.method == 'POST' else request.GET.get('servings')
    error = ''
    try:
        servings = int(raw) if raw else recipe.servings
        if not 1 <= servings <= 100:
            raise ValueError
        entries, totals = scale_recipe(recipe, servings)
        _, per_serving = scale_recipe(recipe, 1)
    except (ValueError, ValidationError):
        servings, entries, totals, per_serving = recipe.servings, [], {}, {}
        error = 'Choose 1 to 100 servings and check that each ingredient has a supported portion.'
    if request.method == 'POST' and entries:
        meal = request.POST.get('meal', '')
        if meal not in {'', 'breakfast', 'lunch', 'dinner', 'snack'}:
            error = 'Choose a valid meal.'
        else:
            Consume.objects.bulk_create([
                Consume(user=request.user, food_consumed=ingredient.food, quantity=quantity,
                        unit=ingredient.unit, meal=meal, snapshot=snapshot)
                for ingredient, quantity, snapshot in entries
            ])
            return redirect('c_index')
    return render(request, 'recipe-detail.html', {
        'recipe': recipe, 'entries': entries, 'totals': totals, 'per_serving': per_serving,
        'servings': servings, 'error': error,
    })
