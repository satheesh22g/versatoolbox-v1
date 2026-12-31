from django import forms


class RecipeForm(forms.Form):
    ingredients = forms.CharField(
        label='Ingredient', max_length=100,
        widget=forms.TextInput(attrs={'placeholder': 'e.g. chickpeas'}),
    )
