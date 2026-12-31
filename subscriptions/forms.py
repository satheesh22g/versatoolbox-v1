from datetime import date
from decimal import Decimal

from django import forms
from django.core.validators import MinValueValidator

from .models import Payment, Subscription


class SubscriptionForm(forms.ModelForm):
    class Meta:
        model = Subscription
        fields = ('name', 'amount', 'cycle', 'next_due', 'category', 'currency', 'start_date',
                  'interval_days', 'automatic', 'payment_method', 'website', 'notes', 'trial_end', 'reminder_days')
        widgets = {field: forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'})
                   for field in ('start_date', 'next_due', 'trial_end')}
        widgets['notes'] = forms.Textarea(attrs={'rows': 3})
        labels = {'next_due': 'Next payment date', 'interval_days': 'Custom interval (days)'}
        help_texts = {'payment_method': 'Use a label such as UPI or card. Never enter account or card numbers.'}

    def __init__(self, *args, today, **kwargs):
        super().__init__(*args, **kwargs)
        self.today = today
        self.fields['amount'].validators.append(MinValueValidator(Decimal('0.01')))
        self.fields['start_date'].required = False
        self.fields['interval_days'].required = False

    def clean(self):
        data = super().clean()
        due = data.get('next_due')
        start = data.get('start_date') or min(self.today, due or self.today)
        data['start_date'] = start
        trial = data.get('trial_end')
        if due and (due < start or not date(1900, 1, 1) <= due <= date(2100, 12, 31)):
            self.add_error('next_due', 'Enter a payment date on or after the start date, between 1900 and 2100.')
        if trial and (trial < start or trial.year > 2100):
            self.add_error('trial_end', 'Enter a trial end date on or after the start date, through 2100.')
        interval = data.get('interval_days')
        if data.get('cycle') == Subscription.Cycle.CUSTOM and not 1 <= (interval or 0) <= 3660:
            self.add_error('interval_days', 'Enter an interval from 1 to 3660 days.')
        elif not interval:
            data['interval_days'] = 28
        return data


class PaymentForm(forms.ModelForm):
    record_expense = forms.BooleanField(required=False, label='Also record this expense in Money Manager')

    class Meta:
        model = Payment
        fields = ('expected', 'paid_on', 'amount')
        widgets = {'expected': forms.HiddenInput(), 'paid_on': forms.DateInput(
            format='%Y-%m-%d', attrs={'type': 'date'})}

    def __init__(self, *args, today, **kwargs):
        super().__init__(*args, **kwargs)
        self.today = today
        self.fields['amount'].validators.append(MinValueValidator(Decimal('0.01')))

    def clean_paid_on(self):
        day = self.cleaned_data['paid_on']
        if not date(1900, 1, 1) <= day <= self.today:
            raise forms.ValidationError('Enter a payment date up to today.')
        return day
