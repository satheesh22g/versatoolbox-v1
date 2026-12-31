"""Import a curated set of FoodData Central detail records exported as JSON."""
from decimal import Decimal, InvalidOperation
import json

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from calories_tracker.models import Food


NUTRIENT_NUMBERS = {
    '208': ('calories', 'kcal'), '203': ('protein', 'g'), '205': ('carbs', 'g'),
    '204': ('fats', 'g'), '291': ('fiber', 'g'), '269': ('sugar', 'g'),
    '307': ('sodium', 'mg'), '606': ('saturated_fat', 'g'),
    '301': ('calcium_mg', 'mg'), '303': ('iron_mg', 'mg'), '401': ('vitamin_c_mg', 'mg'),
}
REQUIRED = {'calories', 'protein', 'carbs', 'fats'}


def reference_record(row):
    if row.get('dataType') not in {'Foundation', 'SR Legacy'}:
        raise ValueError('Use Foundation or SR Legacy reference records.')
    name = str(row.get('description', '')).strip()
    identity = str(row.get('fdcId', ''))
    if not name or not identity.isdecimal() or len(identity) > 12:
        raise ValueError('Missing a valid FDC ID or description.')
    nutrients = {}
    for entry in row.get('foodNutrients', []):
        nutrient = entry.get('nutrient', {})
        key, unit = NUTRIENT_NUMBERS.get(str(nutrient.get('number')), (None, None))
        if not key or str(nutrient.get('unitName', '')).casefold() != unit:
            continue
        try:
            value = Decimal(str(entry.get('amount')))
            if value.is_finite() and 0 <= value <= 100_000:
                nutrients[key] = str(value)
        except InvalidOperation:
            continue
    if not REQUIRED.issubset(nutrients):
        raise ValueError('Missing one or more reference macronutrients.')
    return f'USDA FoodData Central #{identity}', {
        'name': name[:100], 'reference_grams': Decimal('100'), 'nutrients': nutrients,
        'calories': int(Decimal(nutrients['calories']).quantize(Decimal('1'))),
        **{key: float(nutrients[key]) for key in ('protein', 'carbs', 'fats')},
    }


class Command(BaseCommand):
    help = 'Validate a small FDC JSON detail export. Use --apply to import into the configured database.'

    def add_arguments(self, parser):
        parser.add_argument('file')
        parser.add_argument('--apply', action='store_true')

    def handle(self, *args, **options):
        try:
            with open(options['file'], 'rb') as source:
                raw = source.read(10 * 1024 * 1024 + 1)
            if len(raw) > 10 * 1024 * 1024:
                raise ValueError('Choose a curated export under 10 MB.')
            payload = json.loads(raw)
            if not isinstance(payload, list) or not 1 <= len(payload) <= 500:
                raise ValueError('Provide a JSON array containing 1 to 500 FDC detail records.')
            records = dict(reference_record(row) for row in payload)
        except (OSError, ValueError, AttributeError, TypeError) as error:
            raise CommandError(f'Unable to validate FDC source: {error}') from error
        if options['apply']:
            with transaction.atomic():
                for source, fields in records.items():
                    if not Food.objects.filter(owner__isnull=True, source=source).exists():
                        Food.objects.create(source=source, **fields)
            self.stdout.write(f'Processed {len(records)} attributed reference records; existing sources retained.')
        else:
            self.stdout.write(f'Validated {len(records)} attributed reference records. No database writes.')
