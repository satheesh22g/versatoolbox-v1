from django import forms
from .models import Budget, Expense


class ExpenseForm(forms.ModelForm):
    class Meta:
        model = Expense
        fields = ['kind', 'amount', 'currency', 'date', 'category', 'account',
                  'payment_method', 'description', 'notes', 'repeats_monthly']
        widgets = {'date': forms.DateInput(attrs={'type': 'date'}),
                   'description': forms.Textarea(attrs={'rows': 3}),
                   'notes': forms.Textarea(attrs={'rows': 2})}

    def __init__(self, data=None, **kwargs):
        if data is not None:
            data = data.copy()
            data.setdefault('kind', Expense.Kind.EXPENSE)
            data.setdefault('currency', Expense.Currency.INR)
        super().__init__(data, **kwargs)

    def clean_amount(self):
        amount = self.cleaned_data['amount']
        if amount <= 0:
            raise forms.ValidationError('Enter an amount greater than zero.')
        return amount


class BudgetForm(forms.ModelForm):
    class Meta:
        model = Budget
        fields = ['month', 'currency', 'category', 'limit']
        widgets = {'month': forms.DateInput(attrs={'type': 'date'})}

    def clean_month(self):
        return self.cleaned_data['month'].replace(day=1)

    def clean_limit(self):
        value = self.cleaned_data['limit']
        if value <= 0:
            raise forms.ValidationError('Enter a limit greater than zero.')
        return value

from .models import SavingsGoal


class SavingsGoalForm(forms.ModelForm):
    class Meta:
        model = SavingsGoal
        fields = ['name', 'currency', 'target', 'saved']

    def clean_target(self):
        value = self.cleaned_data['target']
        if value <= 0:
            raise forms.ValidationError('Enter a target above zero.')
        return value

    def clean_saved(self):
        value = self.cleaned_data['saved']
        if value < 0:
            raise forms.ValidationError('Enter a nonnegative saved amount.')
        return value
