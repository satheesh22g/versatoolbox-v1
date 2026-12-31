from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import OperationalError, ProgrammingError, transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_http_methods, require_POST

from .forms import MODELS, SECTIONS, TripForm, record_form
from .models import Activity, CATEGORIES, Packing, Trip, TripAlert
from .services import (MODES, NEARBY, active_alerts, calendar_export, calendar_link, ledger_action, location,
                       map_link, map_place_id, route_segments, settlements, trip_today)

TABS = (('overview','Overview'),('itinerary','Itinerary'),('bookings','Bookings'),('budget','Budget'),
        ('packing','Packing'),('places','Places and Notes'))
PACKS = {
    'Weekend': ('Clothing:Change of clothes','Personal care:Toothbrush','Essentials:Reusable bottle'),
    'Road trip': ('Essentials:First aid kit','Documents:Driving licence','Electronics:Car charger'),
    'Beach vacation': ('Clothing:Swimwear','Personal care:Sunscreen','Essentials:Towel'),
    'International travel': ('Documents:Passport','Documents:Travel insurance','Electronics:Power adapter'),
    'Business trip': ('Electronics:Laptop','Clothing:Work outfit','Documents:Meeting agenda'),
    'Trekking': ('Clothing:Hiking boots','Essentials:Headlamp','Medication:First aid kit'),
}


def owned(request, pk):
    return get_object_or_404(Trip, owner=request.user, pk=pk)


def date_value(value, default):
    try:
        return parse_date(value or '') or default
    except ValueError:
        return default


def summary(trip):
    today = trip_today(trip)
    days = (trip.start-today).days
    return {'trip':trip, 'countdown':f'Departs in {days} day'+('s' if days!=1 else '') if days>0 else
            'Departs today' if days==0 else 'Trip underway' if today<=trip.end else 'Trip completed',
            'status':'Archived' if trip.archived else 'Upcoming' if days>0 else 'Ongoing' if today<=trip.end else 'Completed'}


def missing_schema(error):
    text = str(error).lower()
    return 'trips_' in text and ('no such table' in text or 'does not exist' in text)


@login_required
def index(request):
    try:
        rows = [summary(trip) for trip in Trip.objects.filter(owner=request.user)[:150]]
    except (OperationalError, ProgrammingError) as error:
        if not missing_schema(error):
            raise
        return render(request,'trips/setup.html',status=503)
    return render(request,'trips/index.html',{'rows':rows})


@login_required
@require_http_methods(['GET','POST'])
def edit(request, pk=None):
    trip = owned(request,pk) if pk else None
    initial = {'zone':request.session.get('subscription_timezone','Asia/Kolkata')}
    form = TripForm(request.POST if request.method=='POST' else None,instance=trip,initial=initial if not trip else None)
    if form.is_valid():
        trip = form.save(commit=False)
        trip.owner=request.user
        trip.save()
        return redirect('trips:workspace',pk=trip.pk,section='overview')
    return render(request,'trips/form.html',{'form':form,'trip':trip,'heading':'Edit trip' if trip else 'New trip'})


def enrich(record, trip, events=False):
    query = location(record) if hasattr(record,'address') else record.location
    record.view_map = map_link('search', query=query) if query else ''
    record.directions = map_link('dir', destination=query) if query else ''
    if hasattr(record, 'map_url') and (place_id := map_place_id(record)):
        record.view_map = map_link('search', query='restaurant', query_place_id=place_id)
        record.directions = map_link('dir', destination='restaurant', destination_place_id=place_id)
    if events:
        record.calendar = calendar_link(record,trip)
        record.event_kind = 'activity' if isinstance(record,Activity) else 'booking'
    return record


def finance(trip, expenses, activities, bookings):
    estimates, actual, daily, spending = defaultdict(Decimal),defaultdict(Decimal),defaultdict(Decimal),defaultdict(Decimal)
    mapped = {(row.booking_id,row.currency):row.amount for row in expenses if row.booking_id}
    for row in expenses:
        target = actual if row.actual else estimates
        target[row.currency]+=row.amount
        if row.actual and row.currency==trip.currency:
            daily[row.date]+=row.amount
            spending[row.category]+=row.amount
    estimates[trip.currency] += sum((r.estimated for r in activities),Decimal(0))
    commitments = defaultdict(Decimal)
    for row in bookings:
        if row.status in ('confirmed','completed'):
            commitments[row.currency]+=max(Decimal(0),row.amount-mapped.get((row.pk,row.currency),Decimal(0)))
    budgets={r.category:r.amount for r in trip.allocation_set.all()}
    balances, transfers=settlements(expenses)
    return {'actual':actual[trip.currency], 'remaining':trip.budget-actual[trip.currency],
            'category_budgets':[(label,budgets.get(key,0),spending[key]) for key,label in CATEGORIES],
            'daily':sorted(daily.items()), 'daily_max':max(daily.values(),default=0) or 1,
            'per_person':actual[trip.currency]/max(1,len(trip.participants)),
            'currencies':[(c,estimates[c],commitments[c],actual[c]) for c in sorted(set(actual)|set(estimates)|set(commitments))],
            'balances':[(currency, sorted(people.items())) for currency,people in sorted(balances.items())],
            'transfers':transfers}


@login_required
def workspace(request,pk,section='overview'):
    if section not in dict(TABS):
        raise Http404
    trip=owned(request,pk)
    today=trip_today(trip)
    day=date_value(request.GET.get('day'), min(trip.end,max(trip.start,today)))
    day=min(trip.end,max(trip.start,day))
    context={'trip':trip,'section':section,'tabs':TABS,'summary':summary(trip),'day':day,'today':today}
    if section in ('overview','budget','bookings','itinerary'):
        activities=list(trip.activity_set.all())
        bookings=list(trip.booking_set.all())
        expenses=list(trip.spending_set.select_related('expense'))
        context.update(finance(trip,expenses,activities,bookings), expenses=expenses)
        context['bookings']=[enrich(row,trip,True) for row in bookings]
        if section=='budget':
            context['allocations']=trip.allocation_set.all()
    if section=='overview':
        valid=[row for row in bookings if row.status!='cancelled']
        upcoming=[row for row in valid if row.starts>=timezone.now()]
        request.trip_alerts = active_alerts(request.user)
        context.update(next_booking=next(iter(upcoming),None),
            next_activities=[r for r in activities if r.day>=today and not r.completed][:4],
            progress=[('Confirmed bookings',sum(r.status in ('confirmed','completed') for r in valid),len(valid)),
                      ('Days planned',len({r.day for r in activities}),trip.days),
                      ('Items packed',trip.packing_set.filter(packed=True).count(),trip.packing_set.count())],
            reminders=[alert for alert in request.trip_alerts if alert.trip_id==trip.pk])
    elif section=='itinerary':
        context['days']=[trip.start+timedelta(days=i) for i in range(trip.days)]
        rows=[enrich(row,trip,True) for row in activities if row.day==day]
        context['activities']=rows
        mode=request.GET.get('mode','driving')
        try:
            context['segments']=route_segments([location(row) for row in rows],mode)
        except ValidationError as error:
            context['route_error']=error.messages[0]
        context.update(modes=MODES,mode=mode)
    elif section=='packing':
        context.update(packing=trip.packing_set.all(),templates=PACKS,
                       packed=trip.packing_set.filter(packed=True).count(),total=trip.packing_set.count())
    elif section=='places':
        places=[enrich(row,trip) for row in trip.place_set.all()]
        selected=request.GET.get('near','')
        destinations=list(dict.fromkeys([trip.destination,*[v.strip() for v in trip.other_destinations.split(',') if v.strip()],
                                         *[row.location or row.title for row in places]]))
        context.update(places=places,notes=trip.note_set.all(),destinations=destinations,
                       nearby=[(category,map_link('search',query=f'{category} near {selected if selected in destinations else trip.destination}'))
                               for category in NEARBY])
    return render(request,'trips/workspace.html',context)


@login_required
@require_http_methods(['GET','POST'])
def record(request,pk,kind,record_id=None):
    trip=owned(request,pk)
    model=MODELS.get(kind)
    if not model:
        raise Http404
    item=get_object_or_404(model,pk=record_id,trip=trip) if record_id else None
    if kind=='spending' and item and item.expense_id:
        messages.error(request,'Reverse the linked Money Manager entry before editing this expense.')
        return redirect('trips:workspace',pk=pk,section='budget')
    day=date_value(request.GET.get('day'),trip.start)
    initial={'currency':trip.currency,'day':day,'date':day}
    with timezone.override(ZoneInfo(trip.zone)):
        form=record_form(kind)(request.POST if request.method=='POST' else None,trip=trip,instance=item,initial=initial if not item else None)
        if form.is_valid():
            created=form.save(commit=False)
            created.trip=trip
            if kind=='activity' and (not item or {'day','start_time'}.intersection(form.changed_data)):
                peers=list(trip.activity_set.filter(day=created.day).exclude(pk=created.pk).order_by('position','pk'))
                before=[peer for peer in peers if not created.start_time or (peer.start_time and peer.start_time<=created.start_time)]
                peers.insert(len(before),created)
                for index,peer in enumerate(peers,1):
                    peer.position=index
                with transaction.atomic():
                    created.save()
                    trip.activity_set.bulk_update([peer for peer in peers if peer is not created],['position'])
            else:
                created.save()
            url=reverse('trips:workspace',args=[pk,SECTIONS[kind]])
            return redirect(url+f'?day={created.day.isoformat()}' if kind=='activity' else url)
        return render(request,'trips/form.html',{'form':form,'trip':trip,'heading':('Edit ' if item else 'Add ')+kind})


@login_required
@require_POST
def action(request,pk):
    trip=owned(request,pk)
    operation=request.POST.get('action')
    kind=request.POST.get('kind','')
    section=SECTIONS.get(kind,'overview')
    day=''
    if operation=='archive':
        trip.archived=not trip.archived
        trip.save(update_fields=['archived'])
    elif operation=='remove-trip' and request.POST.get('confirm')=='on':
        trip.delete()
        return redirect('trips:index')
    elif operation=='copy-trip':
        with transaction.atomic():
            original=trip
            trip=Trip.objects.get(pk=pk)
            trip.pk=None
            trip.name=(trip.name+' (copy)')[:100]
            trip.demo_key=None
            trip.archived=False
            trip.departure_reminder=None
            trip.save()
            for record_kind in ('activity','place','packing','note','allocation'):
                model=MODELS[record_kind]
                rows=list(model.objects.filter(trip=original))
                for row in rows:
                    row.pk=None
                    row.trip=trip
                    for flag in ('packed','completed','visited'):
                        if hasattr(row,flag):
                            setattr(row,flag,False)
                    if hasattr(row,'reminder_days'):
                        row.reminder_days=None
                model.objects.bulk_create(rows)
        return redirect('trips:workspace',pk=trip.pk,section='overview')
    elif operation in ('pack-all','reset-pack','template'):
        section='packing'
        if operation=='pack-all':
            trip.packing_set.update(packed=True)
        elif operation=='reset-pack' and request.POST.get('confirm')=='on':
            trip.packing_set.update(packed=False)
        elif operation=='template':
            for value in PACKS.get(request.POST.get('template'),()):
                category,title=value.split(':',1)
                Packing.objects.get_or_create(trip=trip,category=category,title=title)
    elif kind in MODELS:
        try:
            record_id=int(request.POST.get('id',''))
        except ValueError:
            raise Http404
        item=get_object_or_404(MODELS[kind],pk=record_id,trip=trip)
        try:
            if operation=='delete':
                if kind=='spending' and item.expense_id:
                    raise ValidationError('Reverse the linked Money Manager entry first.')
                item.delete()
            elif kind=='packing' and operation=='toggle':
                item.packed=not item.packed
                item.save(update_fields=['packed'])
            elif kind=='spending' and operation in ('link','unlink'):
                ledger_action(item,request.user,operation)
            elif kind=='place' and operation=='schedule':
                selected=date_value(request.POST.get('day'),trip.start)
                if not trip.start<=selected<=trip.end:
                    raise ValidationError('Select a day within the trip.')
                Activity.objects.create(trip=trip,day=selected,title=item.title,location=item.location,address=item.address,
                    coordinates=item.coordinates,map_url=item.map_url,notes=item.notes,estimated=item.estimated,
                    category=item.category,position=trip.activity_set.filter(day=selected).count()+1)
                section,day='itinerary',selected.isoformat()
            elif kind=='activity':
                day=item.day.isoformat()
                if operation=='duplicate':
                    item.pk=None
                    item.completed=False
                    item.reminder_days=None
                    item.save()
                elif operation in ('up','down'):
                    with transaction.atomic():
                        rows=list(trip.activity_set.select_for_update().filter(day=item.day).order_by('position','start_time','pk'))
                        index=rows.index(item)
                        other=index+(-1 if operation=='up' else 1)
                        if 0<=other<len(rows):
                            rows[index],rows[other]=rows[other],rows[index]
                            for index,row in enumerate(rows,1):
                                row.position=index
                            trip.activity_set.bulk_update(rows,['position'])
            else:
                raise ValidationError('That action is unavailable.')
        except ValidationError as error:
            messages.error(request,error.messages[0])
    else:
        return HttpResponse('Choose a supported action.',status=400)
    url=reverse('trips:workspace',args=[pk,section])
    return redirect(url+f'?day={day}' if day else url)


@login_required
def export(request,pk,kind=None,record_id=None):
    trip=owned(request,pk)
    if kind:
        if kind not in ('activity','booking'):
            raise Http404
        records=[get_object_or_404(MODELS[kind],trip=trip,pk=record_id)]
    else:
        records=[*trip.activity_set.all(),*trip.booking_set.exclude(status='cancelled')]
    response=HttpResponse(calendar_export(records,trip,include_notes=request.GET.get('notes')=='1'),content_type='text/calendar; charset=utf-8')
    response['Content-Disposition']='attachment; filename="trip-itinerary.ics"'
    response['Cache-Control']='private, no-store'
    return response


@login_required
def printable(request,pk):
    trip=owned(request,pk)
    days=defaultdict(list)
    for item in trip.activity_set.all():
        days[item.day].append(enrich(item,trip))
    return render(request,'trips/print.html',{'trip':trip,'days':dict(days),'bookings':trip.booking_set.all(),
        'packing':trip.packing_set.all(),'places':[enrich(item,trip) for item in trip.place_set.all()],
        'include_private':request.GET.get('private')=='1','include_budget':request.GET.get('budget')=='1',
        'finance':finance(trip,list(trip.spending_set.all()),[],[])})


@login_required
@require_POST
def notification(request,pk):
    alert=get_object_or_404(TripAlert,pk=pk,trip__owner=request.user)
    action=request.POST.get('action')
    if action not in ('read','dismiss'):
        return HttpResponse('Choose a notification action.',status=400)
    alert.read=True
    alert.dismissed=alert.dismissed or action=='dismiss'
    alert.save(update_fields=['read','dismissed'])
    return redirect('subscriptions:workspace',section='alerts')
