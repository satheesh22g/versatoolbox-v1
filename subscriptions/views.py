from calendar import Calendar
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import OperationalError, ProgrammingError, transaction
from django.db.models import Sum
from django.db.models.functions import TruncMonth
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST

from expense_tracker.models import Expense

from .dates import local_today, month_start, presentation, shift_month
from .forms import PaymentForm, SubscriptionForm
from .models import Payment, PriceChange, Reminder, Subscription
from .reminders import current_reminders, missing_subscription_schema
from .services import confirm_payment, correct_payment, monthly_cost, projected

SECTIONS = (('overview', 'Overview'), ('list', 'Subscriptions'), ('calendar', 'Calendar'),
            ('history', 'History'), ('alerts', 'Alerts'))


def selected_date(value, fallback=None):
    try:
        day = parse_date(value or '')
    except (TypeError, ValueError):
        day = None
    return day if day and 1900 <= day.year <= 2100 else fallback


def subscriptions(user):
    return Subscription.objects.filter(user=user).order_by('next_due', 'pk')


def calendar_data(active, payments, month, today, selected):
    events = defaultdict(list)
    end = shift_month(month, 1)
    for item in active:
        for due in projected(item, month, end):
            status = 'Overdue' if due < today else 'Upcoming'
            events[due].append({'item': item, 'status': status, 'amount': item.amount})
        if item.trial_end and month <= item.trial_end < end:
            events[item.trial_end].append({'item': item, 'status': 'Trial ends'})
    for payment in payments.filter(paid_on__gte=month, paid_on__lt=end, voided=False):
        events[payment.paid_on].append({'item': payment.subscription, 'status': 'Paid',
                                        'amount': payment.amount, 'currency': payment.currency})
    weeks = [[{'date': day, 'current': day.month == month.month, 'events': events.get(day, [])}
              for day in week] for week in Calendar().monthdatescalendar(month.year, month.month)]
    return {'calendar_weeks': weeks, 'agenda': sorted(events.items()),
            'selected_events': events.get(selected, [])}


def overview_data(active, payments, today, span):
    month = month_start(today)
    end = shift_month(month, 1)
    series = defaultdict(list)
    within_week = remaining = Decimal(0)
    categories = defaultdict(Decimal)
    for item in active:
        categories[item.get_category_display()] += monthly_cost(item)
        for due in projected(item, today, today + timedelta(days=max(span, 7) + 1)):
            delta = (due - today).days
            if delta <= 7:
                within_week += item.amount
            if delta <= span:
                series[due].append(item)
        remaining += item.amount * sum(1 for _ in projected(item, month, end))
    actual = payments.filter(voided=False, paid_on__gte=month, paid_on__lt=end).aggregate(
        total=Sum('amount', default=Decimal(0)))['total']
    monthly = sum(categories.values(), Decimal(0))
    nearest = next((item for item in active if item.next_due >= today), active[0] if active else None)
    markers = [{'day': due, 'position': (due - today).days + 1, 'items': items}
               for due, items in sorted(series.items())]
    return {'monthly': monthly, 'yearly': monthly * 12, 'week': within_week, 'remaining': remaining,
            'actual': actual, 'categories': sorted(categories.items(), key=lambda item: -item[1]),
            'timeline': markers, 'timeline_total': sum((item.amount for items in series.values() for item in items), Decimal(0)),
            'spotlight': presentation(nearest, today) if nearest else None,
            'renewals': [presentation(item, today) for item in active]}


@login_required
def workspace(request, section='overview'):
    if section not in dict(SECTIONS):
        raise Http404
    today = local_today(request)
    currency = request.GET.get('currency', Expense.Currency.INR)
    if currency not in Expense.Currency.values:
        currency = Expense.Currency.INR
    rows = subscriptions(request.user)
    try:
        if section == 'alerts':
            context = {'alerts': list(current_reminders(request.user, today))}
        elif section == 'list':
            context = {'items': list(rows.exclude(status=Subscription.Status.ARCHIVED)),
                       'archived': list(rows.filter(status=Subscription.Status.ARCHIVED))}
        else:
            payments = Payment.objects.filter(subscription__user=request.user, currency=currency).select_related('subscription')
            active = list(rows.filter(status=Subscription.Status.ACTIVE, currency=currency))
            if section == 'overview':
                span = int(request.GET['span']) if request.GET.get('span') in ('7', '15', '30') else 15
                context = overview_data(active, payments, today, span)
                context.update(span=span, timeline_days=span+1, spans=(7, 15, 30), range_end=today + timedelta(days=span))
            elif section == 'calendar':
                month = month_start(selected_date(request.GET.get('month'), today))
                selected = selected_date(request.GET.get('day'), today)
                context = calendar_data(active, payments, month, today, selected)
                context.update(month=month, previous_month=shift_month(month, -1), next_month=shift_month(month, 1),
                               selected=selected)
            else:
                start = selected_date(request.GET.get('start'))
                end = selected_date(request.GET.get('end'))
                item_id = request.GET.get('subscription', '')
                if start:
                    payments = payments.filter(paid_on__gte=start)
                if end:
                    payments = payments.filter(paid_on__lte=end)
                if item_id.isascii() and item_id.isdecimal() and len(item_id) < 12:
                    payments = payments.filter(subscription_id=int(item_id))
                month = month_start(today)
                history = payments.filter(voided=False, paid_on__gte=shift_month(month, -5))
                totals = {row['month']: row['total'] for row in history.annotate(
                    month=TruncMonth('paid_on')
                ).order_by().values('month').annotate(total=Sum('amount'))}
                values = [(shift_month(month, step), totals.get(shift_month(month, step), Decimal(0))) for step in range(-5, 1)]
                context = {'payments': payments.order_by('-paid_on', '-pk')[:200], 'items': rows,
                           'start': start, 'end': end, 'item_id': item_id, 'history_values': values,
                           'history_max': max((value for _, value in values), default=0) or 1,
                           'price_changes': PriceChange.objects.filter(subscription__user=request.user,
                               currency=currency).select_related('subscription').order_by('-changed_on', '-pk')[:50]}
    except (OperationalError, ProgrammingError) as error:
        if not missing_subscription_schema(error):
            raise
        return render(request, 'subscriptions/setup.html', status=503)
    context.update(reminder_choices=Subscription._meta.get_field('reminder_days').choices, section=section, sections=SECTIONS, currency=currency, currencies=Expense.Currency.values, today=today)
    return render(request, 'subscriptions/workspace.html', context)


@login_required
def edit(request, pk=None):
    item = get_object_or_404(subscriptions(request.user), pk=pk) if pk else None
    today = local_today(request)
    old_price = (item.amount, item.currency) if item else None
    form = SubscriptionForm(request.POST if request.method == 'POST' else None, instance=item, today=today)
    if form.is_valid():
        result = form.save(commit=False)
        result.user = request.user
        if not item or 'next_due' in form.changed_data or 'cycle' in form.changed_data:
            result.anchor_day = result.next_due.day
        with transaction.atomic():
            result.save()
            if old_price and old_price != (result.amount, result.currency):
                PriceChange.objects.create(subscription=result, changed_on=today,
                                           previous_amount=old_price[0], previous_currency=old_price[1],
                                           amount=result.amount, currency=result.currency)
        messages.success(request, 'Subscription saved.')
        return redirect('subscriptions:detail', pk=result.pk)
    return render(request, 'subscriptions/edit.html', {'form': form, 'item': item})


@login_required
def detail(request, pk):
    item = get_object_or_404(subscriptions(request.user), pk=pk)
    return render(request, 'subscriptions/detail.html', {'item': item,
                  'row': presentation(item, local_today(request)), 'reminder_choices': Subscription._meta.get_field('reminder_days').choices})


@login_required
@require_POST
def state(request, pk):
    item = get_object_or_404(subscriptions(request.user), pk=pk)
    new = request.POST.get('status')
    transitions = {'active': ('paused', 'cancelled'), 'paused': ('active', 'cancelled'),
                   'cancelled': ('archived',), 'archived': ()}
    if new not in transitions[item.status]:
        return HttpResponse('This status change is not available.', status=400)
    subscriptions(request.user).filter(pk=pk, status=item.status).update(status=new)
    return redirect('subscriptions:detail', pk=pk)


@login_required
@require_POST
def reminder(request, pk):
    item = get_object_or_404(subscriptions(request.user), pk=pk)
    value = request.POST.get('days', '3')
    if value not in ('0', '1', '3', '7'):
        return HttpResponse('Choose a supported reminder interval.', status=400)
    item.reminder_days = int(value) if request.POST.get('enabled') == 'on' else None
    item.save(update_fields=['reminder_days'])
    messages.success(request, 'Reminder preference saved.')
    return redirect('subscriptions:detail', pk=pk)


@login_required
def pay(request, pk):
    item = get_object_or_404(subscriptions(request.user), pk=pk)
    today = local_today(request)
    form = PaymentForm(request.POST if request.method == 'POST' else None, today=today,
                       initial={'expected': item.next_due, 'paid_on': today, 'amount': item.amount})
    if form.is_valid():
        data = form.cleaned_data
        try:
            confirm_payment(item, data['expected'], data['paid_on'], data['amount'], data['record_expense'])
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, 'Payment confirmed and renewal advanced.')
            return redirect(reverse('subscriptions:workspace', args=['history']) + '?currency=' + item.currency)
    return render(request, 'subscriptions/pay.html', {'item': item, 'form': form})


@login_required
@require_POST
def reverse_payment(request, pk):
    payment = get_object_or_404(Payment, pk=pk, subscription__user=request.user)
    try:
        correct_payment(payment)
    except ValidationError as error:
        messages.error(request, error.messages[0])
    else:
        messages.success(request, 'Payment reversed and expected renewal restored.')
    return redirect(reverse('subscriptions:workspace', args=['history']) + '?currency=' + payment.currency)


@login_required
@require_POST
def notification(request, pk):
    item = get_object_or_404(Reminder, pk=pk, subscription__user=request.user)
    action = request.POST.get('action')
    if action not in ('read', 'dismiss'):
        return HttpResponse('Choose a notification action.', status=400)
    item.read = True
    item.dismissed = item.dismissed or action == 'dismiss'
    item.save(update_fields=['read', 'dismissed'])
    return redirect('subscriptions:workspace', section='alerts')


@login_required
@require_POST
def browser_timezone(request):
    key = request.POST.get('timezone', '')[:100]
    try:
        ZoneInfo(key)
    except (ValueError, ZoneInfoNotFoundError):
        return JsonResponse({'error': 'Unknown time zone.'}, status=400)
    changed = request.session.get('subscription_timezone') != key
    if changed:
        request.session['subscription_timezone'] = key
    return JsonResponse({'changed': changed})
