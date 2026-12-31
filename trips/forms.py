from datetime import date
from decimal import Decimal
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django import forms
from django.core.exceptions import ValidationError

from .models import Activity, Allocation, Booking, Note, Packing, Place, Spending, Trip
from .services import shares_for


class TripForm(forms.ModelForm):
    class Meta:
        model = Trip
        exclude = ('owner','archived','demo_key')
        widgets = {key: forms.DateInput(format='%Y-%m-%d', attrs={'type':'date'}) for key in ('start','end')}

    def clean(self):
        data = super().clean()
        start, end = data.get('start'), data.get('end')
        if start and end and (not date(1900,1,1) <= start <= end <= date(2100,12,31) or (end-start).days > 365):
            self.add_error('end','Enter a valid date range of up to 366 days.')
        names = [name.strip() for name in data.get('travelers','').split(',') if name.strip()]
        if not names or len(names) > 20 or len(set(names)) != len(names) or any(len(name)>60 for name in names):
            self.add_error('travelers','Enter 1 to 20 distinct nicknames, at most 60 characters each.')
        if self.instance.pk and start and end and self.instance.activity_set.exclude(day__range=(start,end)).exists():
            self.add_error('end','Move activities outside the proposed travel dates before changing the trip range.')
        if self.instance.pk and names and self.instance.spending_set.filter(actual=True).exists():
            for payer, shares in self.instance.spending_set.filter(actual=True).values_list('payer','shares'):
                if set(shares) - set(names) or (payer and payer not in names):
                    self.add_error('travelers','Keep nicknames referenced by shared expenses.')
                    break
        return data

    def clean_zone(self):
        value = self.cleaned_data['zone']
        try:
            ZoneInfo(value)
        except (ValueError, ZoneInfoNotFoundError) as error:
            raise ValidationError('Enter an IANA time zone, such as Asia/Kolkata.') from error
        return value


MODELS = {'activity':Activity, 'booking':Booking, 'packing':Packing, 'place':Place, 'note':Note,
          'spending':Spending, 'allocation':Allocation}
EXCLUDES = {'activity':('position',), 'spending':('shares','expense')}
SECTIONS = {'activity':'itinerary','booking':'bookings','packing':'packing','place':'places',
            'note':'places','spending':'budget','allocation':'budget'}


class RecordForm(forms.ModelForm):
    def __init__(self, *args, trip, **kwargs):
        self.trip = trip
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if isinstance(field, forms.DateTimeField):
                field.widget = forms.DateTimeInput(format='%Y-%m-%dT%H:%M', attrs={'type':'datetime-local'})
            elif isinstance(field, forms.DateField):
                field.widget = forms.DateInput(format='%Y-%m-%d', attrs={'type':'date'})
            elif isinstance(field, forms.TimeField):
                field.widget = forms.TimeInput(format='%H:%M', attrs={'type':'time'})
        if isinstance(self.instance, Spending):
            self.fields['booking'].queryset = trip.booking_set.exclude(status='cancelled')
            names = [(name,name) for name in trip.participants]
            self.fields['payer'] = forms.ChoiceField(choices=[('','None'),*names],required=False)
            self.fields['shared_with'] = forms.MultipleChoiceField(choices=names, required=False,
                                                                   widget=forms.CheckboxSelectMultiple)
            self.fields['split'] = forms.ChoiceField(choices=[('equal','Equal'),('amount','Custom amounts'),
                                                            ('percent','Percentages')],required=False)
            self.fields['allocations'] = forms.CharField(required=False, max_length=1600,
                help_text='For custom splits use Name=number, separated by commas.')
            if self.instance.shares:
                self.initial.update(shared_with=list(self.instance.shares), split='amount',
                                    allocations=', '.join(f'{key}={value}' for key,value in self.instance.shares.items()))

    def clean(self):
        data = super().clean()
        for field in ('map_url','website'):
            if data.get(field) and urlsplit(data[field]).scheme not in ('http','https'):
                self.add_error(field,'Use an HTTP or HTTPS address.')
        if data.get('coordinates'):
            try:
                lat, lon = map(Decimal,data['coordinates'].split(','))
                if not lat.is_finite() or not lon.is_finite() or not (-90 <= lat <= 90 and -180 <= lon <= 180):
                    raise ValueError
            except (ValueError,ArithmeticError):
                self.add_error('coordinates','Enter valid latitude and longitude.')
        day = data.get('day')
        if day and not self.trip.start <= day <= self.trip.end:
            self.add_error('day','Select a day within the trip.')
        for start,end in (('start_time','end_time'),('starts','ends')):
            if data.get(end) and (not data.get(start) or data[end] <= data[start]):
                self.add_error(end,'The end must be after the start.')
        if isinstance(self.instance, (Allocation,Packing)):
            keys = ('category','title') if isinstance(self.instance,Packing) else ('category',)
            if all(key in data for key in keys) and self._meta.model.objects.filter(
                trip=self.trip, **{key:data[key] for key in keys}
            ).exclude(pk=self.instance.pk).exists():
                self.add_error(keys[-1],'This item already exists.')
        if isinstance(self.instance, Spending):
            selected, payer = data.get('shared_with'), data.get('payer')
            if bool(selected) != bool(payer):
                self.add_error('payer','Choose both a payer and the participants sharing this expense.')
            elif selected and data.get('amount'):
                try:
                    entries = dict(token.strip().split('=',1) for token in data.get('allocations','').split(',') if token.strip())
                    entries = {key.strip():value.strip() for key,value in entries.items()}
                    self.instance.shares = shares_for(data['amount'],selected,data.get('split') or 'equal',entries)
                except (ValueError, ValidationError, ArithmeticError) as error:
                    self.add_error('allocations',error if isinstance(error,ValidationError) else 'Enter valid allocations.')
            else:
                self.instance.shares = {}
        return data


def record_form(kind):
    return forms.modelform_factory(MODELS[kind],form=RecordForm,exclude=('trip',*EXCLUDES.get(kind,())))
