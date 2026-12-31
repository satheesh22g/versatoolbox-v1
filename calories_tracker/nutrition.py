"""Scale declared food reference values without guessing weights or nutrients."""
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError

NUTRIENTS = ('calories', 'protein', 'carbs', 'fats', 'fiber', 'sugar', 'sodium')
NUTRIENT_UNITS = {key: {'calories': 'kcal', 'sodium': 'mg'}.get(key, 'g') for key in NUTRIENTS}
UNITS = ('serving', 'g', 'ml', 'piece', 'cup', 'tbsp', 'tsp')


def _decimal(value):
    try:
        result = Decimal(str(value))
        return result if result.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def portion_snapshot(food, quantity, unit):
    amount = _decimal(quantity)
    if amount is None or not 0 < amount <= 10000 or unit not in UNITS:
        raise ValidationError('Choose a positive portion quantity and supported unit.')
    if unit == 'serving':
        ratio = amount
    else:
        grams = Decimal('1') if unit == 'g' else _decimal(food.portion_grams.get(unit))
        if not grams or grams <= 0 or not food.reference_grams:
            raise ValidationError('This food has no reference weight for that unit. Choose a serving.')
        ratio = amount * grams / food.reference_grams
    declared = {'calories': food.calories, 'protein': food.protein, 'carbs': food.carbs, 'fats': food.fats,
                **food.nutrients}
    values = {}
    for key, value in declared.items():
        number = _decimal(value)
        values[key] = str((number * ratio).quantize(Decimal('0.001'))) if number is not None and number >= 0 else None
    for key in NUTRIENTS:
        values.setdefault(key, None)
    return {'source': food.source or 'Legacy estimate; reference weight unverified', 'values': values}


def sum_snapshots(snapshots, keys=NUTRIENTS):
    snapshots = list(snapshots)
    summary = {}
    for key in keys:
        amounts = [_decimal(snapshot.get(key)) for snapshot in snapshots]
        known = [amount for amount in amounts if amount is not None]
        summary[key] = {'total': sum(known, Decimal(0)) if known else None,
                        'unit': NUTRIENT_UNITS.get(key, ''),
                        'complete': bool(amounts) and len(known) == len(amounts)}
    return summary
