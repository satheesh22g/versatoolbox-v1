"""Input validation for birth moments, including daylight-saving ambiguity."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django import forms

from .panchangam import CITIES


class BirthForm(forms.Form):
    birth_date = forms.DateField(label='Birth date', widget=forms.DateInput(attrs={'type': 'date'}))
    birth_time = forms.TimeField(label='Local birth time', widget=forms.TimeInput(attrs={'type': 'time', 'step': 1}))
    city = forms.ChoiceField(label='Birth location', choices=[(name, name) for name in CITIES])
    zone = forms.CharField(
        label='Birth time zone', initial='Asia/Kolkata', max_length=80,
        help_text='Use an IANA time zone, such as Asia/Kolkata. Select the time zone used to record the birth time.',
    )

    def clean(self):
        data = super().clean()
        day, clock, key = (data.get(field) for field in ('birth_date', 'birth_time', 'zone'))
        if day and not 1900 <= day.year <= 2100:
            self.add_error('birth_date', 'Choose a year from 1900 to 2100.')
        if not day or not clock or not key or self.errors:
            return data
        try:
            zone = ZoneInfo(key)
        except (ValueError, ZoneInfoNotFoundError):
            self.add_error('zone', 'Enter a recognized IANA time zone.')
            return data

        wall = datetime.combine(day, clock)
        candidates = {
            wall.replace(tzinfo=zone, fold=fold).astimezone(UTC) for fold in (0, 1)
        }
        valid = [instant for instant in candidates
                 if instant.astimezone(zone).replace(tzinfo=None) == wall]
        if len(valid) != 1:
            self.add_error('birth_time', 'This local time is ambiguous or does not exist in that time zone.')
        else:
            data['instant'] = valid[0].astimezone(zone)
        return data
