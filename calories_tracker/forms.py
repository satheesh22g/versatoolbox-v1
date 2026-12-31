from decimal import Decimal

from django import forms

from .models import Food
from .nutrition import UNITS


class PortionForm(forms.Form):
    quantity = forms.DecimalField(max_digits=8, decimal_places=3, min_value=Decimal('.001'), max_value=10000, initial=1)
    unit = forms.ChoiceField(choices=[(unit, unit) for unit in UNITS])
    meal = forms.ChoiceField(choices=[('', 'Unassigned'), ('breakfast', 'Breakfast'), ('lunch', 'Lunch'),
                                     ('dinner', 'Dinner'), ('snack', 'Snack')], required=False)


class CustomFoodForm(forms.ModelForm):
    class Meta:
        model = Food
        fields = ['name', 'aliases', 'preparation', 'source', 'reference_grams', 'calories', 'protein', 'carbs', 'fats']

    def clean(self):
        values = super().clean()
        for name in ('reference_grams', 'calories', 'protein', 'carbs', 'fats'):
            value = values.get(name)
            if value is not None and (value < 0 or name == 'reference_grams' and value == 0):
                self.add_error(name, 'Enter a valid nonnegative reference value or positive reference weight.')
        return values


from .models import NutritionTarget


class NutritionTargetForm(forms.ModelForm):
    class Meta:
        model = NutritionTarget
        fields = ['calories', 'protein', 'carbs', 'fats', 'water_ml']
        labels = {'calories': 'Calories (kcal)', 'protein': 'Protein (g)',
                  'carbs': 'Carbohydrates (g)', 'fats': 'Fat (g)', 'water_ml': 'Water (mL)'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.min_value = 1

    def clean(self):
        data = super().clean()
        for name, value in data.items():
            if value is not None and not 1 <= value <= 100_000:
                self.add_error(name, 'Enter a value from 1 to 100,000, or leave it blank.')
        return data


class WaterForm(forms.Form):
    millilitres = forms.IntegerField(label='Water logged today (mL)', min_value=0, max_value=20000)
