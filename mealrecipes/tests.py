import pytest

from calories_tracker.models import Food
from mealrecipes.models import Recipe, RecipeIngredient

def test_recipe_provider_links_allow_only_web_urls():
    from mealrecipes.views import _http_url

    assert _http_url('https://example.test/recipe') == 'https://example.test/recipe'
    assert not _http_url('javascript:alert(1)')
    assert not _http_url('//example.test/recipe')
    assert not _http_url('https://person@example.test/private')


@pytest.mark.django_db
def test_recipe_uses_scaled_portions_and_preserves_unknown_nutrients(client, django_user_model):
    owner = django_user_model.objects.create_user(username='recipe-audit', email='recipe-audit@example.test')
    food = Food.objects.create(name='Reference lentils', calories=120, carbs=20, protein=9, fats=1,
                               reference_grams=100, nutrients={'sodium': 5})
    recipe = Recipe.objects.create(owner=owner, name='Lentil bowl', servings=2)
    RecipeIngredient.objects.create(recipe=recipe, food=food, quantity=200, unit='g')
    client.force_login(owner)

    page = client.get(f'/recipes/{recipe.pk}/', {'servings': 3})

    assert b'360 kcal' in page.content
    assert b'120 kcal' in page.content
    assert b'15 mg' in page.content
    assert page.context['totals']['fiber']['total'] is None
