from calendar import monthrange
from datetime import date
from functools import lru_cache

from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .panchangam import CITIES, LOCAL, calendar_day, named_elements
from .panchangam_ephemeris import ephemeris_time
from .panchangam_forms import BirthForm


@lru_cache(maxsize=16)
def month_calendar(year, month, city, telugu):
    return tuple(calendar_day(date(year, month, day), city, telugu, monthly=True)
                 for day in range(1, monthrange(year, month)[1] + 1))


@require_http_methods(['GET', 'HEAD', 'POST'])
def panchangam(request):
    today = timezone.localdate(timezone=LOCAL)
    try:
        day = date.fromisoformat(request.GET.get('date', ''))
        if not 1900 <= day.year <= 2100:
            raise ValueError
    except ValueError:
        day = today
    city = request.GET.get('city', 'Hyderabad')
    if city not in CITIES:
        city = 'Hyderabad'
    telugu = request.GET.get('lang') == 'te'
    monthly = request.GET.get('view') == 'month'
    form = BirthForm(request.POST if request.method == 'POST' else None, initial={'city': city})
    birth = None
    if form.is_valid():
        instant = form.cleaned_data['instant']
        birth = named_elements(ephemeris_time(instant), telugu)
        birth.update(instant=instant, city=form.cleaned_data['city'])

    days = month_calendar(day.year, day.month, city, telugu) if monthly else [calendar_day(day, city, telugu)]
    response = render(request, 'panchangam.html', {
        'days': days,
        'date': day, 'city': city, 'cities': CITIES, 'telugu': telugu, 'monthly': monthly,
        'birth_form': form, 'birth': birth,
    })
    if request.method == 'POST':
        response['Cache-Control'] = 'private, no-store'
    return response
