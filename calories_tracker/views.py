from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST

from .forms import CustomFoodForm, NutritionTargetForm, PortionForm, WaterForm
from .models import Consume, Food, NutritionTarget, WaterEntry
from .nutrition import NUTRIENT_UNITS, portion_snapshot, sum_snapshots


def _foods(user):
    return Food.objects.filter(Q(owner__isnull=True) | Q(owner=user))


def _selected_date(request):
    try:
        return parse_date(request.GET.get('consume_date') or request.POST.get('consume_date') or '') or timezone.localdate()
    except ValueError:
        return timezone.localdate()


@login_required
def c_index(request):
    selected_date = _selected_date(request)
    search = request.GET.get('q', '').strip()[:100]
    choices = _foods(request.user)
    foods = choices.filter(Q(name__icontains=search) | Q(aliases__icontains=search)) if search else choices.none()
    selected_food = None
    raw_food_id = request.POST.get('food_consumed') if request.method == 'POST' else request.GET.get('food')
    if raw_food_id and raw_food_id.isascii() and raw_food_id.isdecimal() and len(raw_food_id) <= 18:
        selected_food = get_object_or_404(choices, pk=int(raw_food_id))
    elif raw_food_id:
        raise Http404
    logging_food = bool(search or selected_food or request.GET.get('panel') == 'log')
    form = PortionForm(request.POST if request.method == 'POST' and 'quantity' in request.POST else None)
    error = ''
    preview = None
    if request.method == 'POST' and selected_food:
        food = selected_food
        values = form.cleaned_data if form.is_valid() else None
        if not form.is_bound:
            values = {'quantity': 1, 'unit': 'serving', 'meal': ''}
        if values:
            try:
                preview = portion_snapshot(food, values['quantity'], values['unit'])
            except ValidationError as invalid:
                error = invalid.messages[0]
            else:
                if request.POST.get('action') != 'preview':
                    Consume.objects.create(user=request.user, food_consumed=food, snapshot=preview, **values)
                    return redirect('c_index')

    consumed = list(Consume.objects.filter(user=request.user, date=selected_date)
                    .select_related('food_consumed').order_by('pk'))
    meal_order = ('breakfast', 'lunch', 'dinner', 'snack', '')
    order = {meal: index for index, meal in enumerate(meal_order)}
    consumed.sort(key=lambda entry: order.get(entry.meal, len(order)))
    for entry in consumed:
        entry.nutrition = entry.snapshot or portion_snapshot(entry.food_consumed, entry.quantity, 'serving')
    totals = sum_snapshots(entry.nutrition['values'] for entry in consumed)
    targets = NutritionTarget.objects.filter(user=request.user).first()
    water = WaterEntry.objects.filter(user=request.user, date=selected_date).first()
    for key, item in totals.items():
        if not consumed:
            item.update(total=0, complete=True)
        item['target'] = getattr(targets, key, None)
    context = {
        'water_ml': water.millilitres if water else None,
        'water_target': targets.water_ml if targets else None,
        'water_form': WaterForm(initial={'millilitres': water.millilitres} if water and selected_date == timezone.localdate() else None),
        'foods': foods.order_by('name', 'pk')[:20], 'consumed_food': consumed,
        'selected_date': selected_date.isoformat(), 'form': form, 'preview': preview,
        'selected_day': selected_date, 'today': timezone.localdate(),
        'preview_values': [(key, value, NUTRIENT_UNITS[key])
                           for key, value in (preview or {}).get('values', {}).items()
                           if key in NUTRIENT_UNITS and value is not None],
        'error': error, 'search': search, 'totals': totals,
        'selected_food': selected_food, 'logging_food': logging_food,
        **{f'total_{key}': item['total'] or 0 for key, item in totals.items()},
    }
    return render(request, 'cal_index.html', context)


@login_required
def custom_food(request):
    form = CustomFoodForm(request.POST if request.method == 'POST' else None)
    if form.is_valid():
        food = form.save(commit=False)
        food.owner = request.user
        food.source = food.source or 'User provided estimate'
        food.save()
        return redirect('c_index')
    return render(request, 'nutrition-form.html', {'form': form, 'heading': 'Add custom food'})


@login_required
def edit_consume(request, id):
    entry = get_object_or_404(Consume.objects.select_related('food_consumed'), user=request.user, pk=id)
    form = PortionForm(request.POST if request.method == 'POST' else None,
                       initial={'quantity': entry.quantity, 'unit': entry.unit, 'meal': entry.meal})
    if form.is_valid():
        values = form.cleaned_data
        try:
            snapshot = portion_snapshot(entry.food_consumed, values['quantity'], values['unit'])
        except ValidationError as error:
            form.add_error(None, error)
        else:
            for name, value in values.items():
                setattr(entry, name, value)
            entry.snapshot = snapshot
            entry.save(update_fields=[*values, 'snapshot'])
            return redirect('c_index')
    return render(request, 'nutrition-form.html', {'form': form, 'heading': 'Edit food entry'})


@login_required
@require_POST
def delete_consume(request, id):
    entry = get_object_or_404(Consume, pk=id, user=request.user)
    entry.delete()
    return redirect('c_index')



@login_required
def nutrition_targets(request):
    target = NutritionTarget.objects.filter(user=request.user).first()
    form = NutritionTargetForm(request.POST if request.method == 'POST' else None, instance=target)
    if form.is_valid():
        values = form.save(commit=False)
        values.user = request.user
        values.save()
        return redirect('c_index')
    return render(request, 'nutrition-form.html', {'form': form, 'heading': 'Set your own nutrition targets'})


@login_required
@require_POST
def log_water(request):
    form = WaterForm(request.POST)
    if form.is_valid():
        WaterEntry.objects.update_or_create(
            user=request.user, date=timezone.localdate(),
            defaults={'millilitres': form.cleaned_data['millilitres']},
        )
        return redirect('c_index')
    return render(request, 'nutrition-form.html', {'form': form, 'heading': 'Log water'})

@login_required
def nutrition_history(request):
    from collections import defaultdict
    from datetime import timedelta

    end = _selected_date(request)
    days = 30 if request.GET.get('days') == '30' else 7
    start = end - timedelta(days=min(days - 1, (end - end.min).days))
    by_date = defaultdict(list)
    entries = (Consume.objects.filter(user=request.user, date__range=(start, end))
               .select_related('food_consumed').order_by('date', 'pk'))
    for entry in entries:
        snapshot = entry.snapshot or portion_snapshot(entry.food_consumed, entry.quantity, 'serving')
        by_date[entry.date].append(snapshot['values'])
    history = [
        (date, len(snapshots), sum_snapshots(snapshots))
        for date, snapshots in sorted(by_date.items(), reverse=True)
    ]
    calories = {day: totals['calories'] for day, _, totals in history}
    max_calories = max((value['total'] or 0 for value in calories.values()), default=0) or 1
    series = []
    for index in range((end - start).days + 1):
        day = start + timedelta(days=index)
        value = calories.get(day)
        series.append({'day': day, 'value': value, 'max': max_calories})
    response = render(request, 'nutrition-history.html', {
        'start': start, 'end': end, 'end_filter': end.isoformat(), 'days': days, 'history': history, 'series': series,
    })
    response['Cache-Control'] = 'private, no-store'
    return response
