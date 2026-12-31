import csv
from datetime import date

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q, Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.functional import lazy
from django.views.decorators.http import require_POST

from .analytics import historical_totals, next_monthly_date, totals
from .forms import BudgetForm, ExpenseForm, SavingsGoalForm
from .models import Budget, Expense, SavingsGoal


def _filters(request):
    currency = request.GET.get('currency', 'INR')
    if currency not in Expense.Currency.values:
        currency = 'INR'
    month = request.GET.get('month', '')[:7]
    try:
        selected = date.fromisoformat(f'{month}-01')
    except ValueError:
        selected = timezone.localdate().replace(day=1)
    if not 1900 <= selected.year <= 2200:
        selected = timezone.localdate().replace(day=1)
    term = request.GET.get('q', '').strip()[:100]
    return currency, selected, term


def _rows(request, currency, selected, term):
    year, month = (selected.year + 1, 1) if selected.month == 12 else (selected.year, selected.month + 1)
    rows = Expense.objects.filter(user=request.user, currency=currency, date__gte=selected,
                                  date__lt=date(year, month, 1))
    if term:
        rows = rows.filter(Q(category__icontains=term) | Q(description__icontains=term)
                           | Q(account__icontains=term) | Q(notes__icontains=term))
    return rows.order_by('-date', '-pk')


def _budget_rows(request, currency, selected):
    month_rows = _rows(request, currency, selected, '')
    by_category = dict(month_rows.filter(kind=Expense.Kind.EXPENSE).order_by()
                       .values('category').annotate(spending=Sum('amount')).values_list('category', 'spending'))
    budgets = list(Budget.objects.filter(user=request.user, month=selected, currency=currency))
    overall = sum(by_category.values())
    for budget in budgets:
        budget.spent = by_category.get(budget.category, 0) if budget.category else overall
    return budgets


@login_required
def expense_list(request):
    section = request.GET.get('section', 'overview')
    sections = (
        ('overview', 'Overview'), ('transactions', 'Transactions'), ('insights', 'Insights'),
        ('planning', 'Budgets and goals'), ('recurring', 'Recurring'),
    )
    if section not in dict(sections):
        section = 'overview'
    currency, selected, term = _filters(request)
    rows = _rows(request, currency, selected, term)
    filter_query = request.GET.copy()
    filter_query.pop('page', None)
    context = {
        'section': section, 'sections': sections,
        'currency': currency, 'currencies': Expense.Currency.values, 'month': selected.strftime('%Y-%m'),
        'term': term, 'filter_query': filter_query.urlencode(),
    }
    if section in ('overview', 'transactions'):
        page = Paginator(rows, 30).get_page(request.GET.get('page'))
        context.update(expenses=page, page=page)
    if section == 'overview':
        categories = list(rows.filter(kind=Expense.Kind.EXPENSE).order_by().values('category')
                          .annotate(spending=Sum('amount')).order_by('-spending'))
        context.update(summary=totals(rows), categories=categories,
                       category_peak=max((row['spending'] for row in categories), default=0))
    if section in ('overview', 'insights'):
        daily_spending = list(
            _rows(request, currency, selected, '').filter(kind=Expense.Kind.EXPENSE)
            .order_by().values('date').annotate(spending=Sum('amount')).order_by('date')
        )
        context.update(daily_spending=daily_spending,
                       day_peak=max((row['spending'] for row in daily_spending), default=0))
    if section in ('planning', 'overview'):
        lookup_budgets = lazy(_budget_rows, list)
        context['budgets'] = lookup_budgets(request, currency, selected)
        if section == 'planning':
            context['goals'] = SavingsGoal.objects.filter(user=request.user, currency=currency).order_by('name')
    if section in ('recurring', 'insights'):
        account_rows = Expense.objects.filter(user=request.user, currency=currency)
        if section == 'recurring':
            recurring = list(account_rows.filter(repeats_monthly=True).order_by('-date', '-pk')[:100])
            today = timezone.localdate()
            for entry in recurring:
                entry.next_date = next_monthly_date(entry.date, today)
            context['recurring'] = sorted(recurring, key=lambda entry: entry.next_date)[:12]
        else:
            months = list(historical_totals(account_rows, selected))
            context.update(months=months, year=selected.year, prior_year=selected.year - 1,
                           previous_year=totals(account_rows.filter(date__year=selected.year - 1)),
                           current_year={key: sum(row[key] for row in months) for key in ('income', 'spending')},
                           month_peak=max((max(row['spending'], row['income']) for row in months), default=0))
    return render(request, 'expense_list.html', context)


@login_required
def add_expense(request, expense_id=None):
    expense = get_object_or_404(Expense, pk=expense_id, user=request.user) if expense_id else None
    form = ExpenseForm(request.POST if request.method == 'POST' else None, instance=expense)
    if form.is_valid():
        transaction = form.save(commit=False)
        transaction.user = request.user
        transaction.save()
        return redirect(f'{reverse("expense_list")}?currency={transaction.currency}&month={transaction.date:%Y-%m}')
    return render(request, 'add_expense.html', {'form': form, 'editing': expense is not None})


@login_required
def manage_budget(request):
    form = BudgetForm(request.POST if request.method == 'POST' else None)
    if form.is_valid():
        values = form.cleaned_data
        Budget.objects.update_or_create(
            user=request.user, month=values['month'], currency=values['currency'],
            category=values['category'].strip(), defaults={'limit': values['limit']},
        )
        return redirect(f'{reverse("expense_list")}?currency={values["currency"]}&month={values["month"]:%Y-%m}')
    return render(request, 'money-budget.html', {'form': form})


@login_required
def export_expenses(request):
    currency, selected, term = _filters(request)
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="transactions.csv"'
    response['Cache-Control'] = 'private, no-store'
    writer = csv.writer(response)
    writer.writerow(['date', 'kind', 'amount', 'currency', 'category', 'account', 'payment_method', 'description', 'notes'])
    for item in _rows(request, currency, selected, term).iterator():
        fields = [item.category, item.account, item.payment_method, item.description, item.notes]
        # Prevent spreadsheet formulas in user-supplied fields.
        fields = ["'" + field if field.lstrip().startswith(('=', '+', '-', '@')) else field for field in fields]
        writer.writerow([item.date, item.kind, item.amount, item.currency, *fields])
    return response


@login_required
@require_POST
def delete_expense(request, expense_id):
    expense = get_object_or_404(Expense, pk=expense_id, user=request.user)
    expense.delete()
    return JsonResponse({'message': 'Expense deleted successfully', 'redirect_url': reverse('expense_list')})

@login_required
def import_expenses(request):
    from io import StringIO

    from django import forms
    from django.db import transaction

    class UploadForm(forms.Form):
        file = forms.FileField(label='Transactions CSV')

    form = UploadForm(request.POST if request.method == 'POST' else None, request.FILES or None)
    if form.is_valid():
        upload = form.cleaned_data['file']
        try:
            raw = upload.read(512 * 1024 + 1)
            if len(raw) > 512 * 1024:
                raise ValueError('Choose a CSV under 512 KB.')
            reader = csv.DictReader(StringIO(raw.decode('utf-8-sig'), newline=''))
            required = {'date', 'amount', 'category', 'description'}
            if not required.issubset(reader.fieldnames or []):
                raise ValueError('Include date, amount, category, and description columns.')
            entries = []
            for index, row in enumerate(reader, 2):
                if index > 501:
                    raise ValueError('Import up to 500 transactions at a time.')
                item_form = ExpenseForm({key: value or '' for key, value in row.items() if key})
                if not item_form.is_valid():
                    raise ValueError(f'Check the values on CSV row {index}. No transactions were added.')
                entry = item_form.save(commit=False)
                entry.user = request.user
                entries.append(entry)
            if not entries:
                raise ValueError('The CSV contains no transactions.')
        except (UnicodeError, csv.Error):
            form.add_error('file', 'Choose a valid UTF-8 CSV file.')
        except ValueError as error:
            form.add_error('file', str(error))
        else:
            with transaction.atomic():
                Expense.objects.bulk_create(entries)
            return redirect('expense_list')
    return render(request, 'money-import.html', {'form': form})



@login_required
def savings_goal(request, pk=None):
    goal = get_object_or_404(SavingsGoal, user=request.user, pk=pk) if pk else None
    form = SavingsGoalForm(request.POST if request.method == 'POST' else None, instance=goal)
    if form.is_valid():
        entry = form.save(commit=False)
        entry.user = request.user
        entry.save()
        return redirect(f'{reverse("expense_list")}?currency={entry.currency}')
    return render(request, 'money-goal.html', {'form': form})



