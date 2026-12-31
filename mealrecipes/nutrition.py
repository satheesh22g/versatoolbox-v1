from decimal import Decimal

from calories_tracker.nutrition import portion_snapshot, sum_snapshots


def scale_recipe(recipe, target_servings):
    ratio = Decimal(target_servings) / Decimal(recipe.servings)
    entries = []
    for ingredient in recipe.ingredients.select_related('food'):
        quantity = ingredient.quantity * ratio
        entries.append((ingredient, quantity, portion_snapshot(ingredient.food, quantity, ingredient.unit)))
    totals = sum_snapshots(snapshot['values'] for _, _, snapshot in entries)
    return entries, totals
