from decimal import Decimal

from django.db.models import Q, Sum

from .models import Expense


def totals(rows):
    result = rows.aggregate(
        income=Sum('amount', filter=Q(kind=Expense.Kind.INCOME), default=Decimal('0')),
        spending=Sum('amount', filter=Q(kind=Expense.Kind.EXPENSE), default=Decimal('0')),
    )
    result['net'] = result['income'] - result['spending']
    return result

def next_monthly_date(original, today):
    from calendar import monthrange
    from datetime import date

    if original >= today:
        return original
    year, month = today.year, today.month
    due = date(year, month, min(original.day, monthrange(year, month)[1]))
    if due < today:
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
        due = date(year, month, min(original.day, monthrange(year, month)[1]))
    return due


def historical_totals(rows, month):
    from django.db.models.functions import TruncMonth

    return list(rows.filter(date__year=month.year).order_by()
                .annotate(period=TruncMonth('date')).values('period')
                .annotate(income=Sum('amount', filter=Q(kind=Expense.Kind.INCOME), default=Decimal('0')),
                          spending=Sum('amount', filter=Q(kind=Expense.Kind.EXPENSE), default=Decimal('0')))
                .order_by('period'))
