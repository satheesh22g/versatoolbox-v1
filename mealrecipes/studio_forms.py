from decimal import Decimal

from django import forms
from django.forms import inlineformset_factory

from calories_tracker.nutrition import UNITS
from .models import Recipe, RecipeIngredient


class CustomRecipeForm(forms.ModelForm):
    servings = forms.IntegerField(min_value=1, max_value=100)
    minutes = forms.IntegerField(min_value=1, max_value=1440, required=False)

    class Meta:
        model = Recipe
        fields = ['name', 'cuisine', 'vegetarian', 'servings', 'minutes', 'instructions']
        widgets = {'instructions': forms.Textarea(attrs={'rows': 5})}


class IngredientForm(forms.ModelForm):
    quantity = forms.DecimalField(max_digits=8, decimal_places=3, min_value=Decimal('.001'), max_value=10000)
    unit = forms.ChoiceField(choices=[(unit, unit) for unit in UNITS])

    class Meta:
        model = RecipeIngredient
        fields = ['food', 'quantity', 'unit']

    def __init__(self, *args, available_foods, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['food'].queryset = available_foods


IngredientSet = inlineformset_factory(Recipe, RecipeIngredient, form=IngredientForm,
                                      extra=5, min_num=1, validate_min=True,
                                      max_num=20, validate_max=True, can_delete=True)
