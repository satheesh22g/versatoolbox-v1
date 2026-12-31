from datetime import date, timedelta
from decimal import Decimal
from io import StringIO
from urllib.parse import parse_qs, urlsplit

import pytest
from django.core.management import call_command
from django.urls import reverse

from expense_tracker.models import Expense

from .models import Activity, Spending, Trip, TripAlert
from .services import active_alerts, route_segments, shares_for, trip_today


@pytest.fixture
def trip(client,django_user_model):
    user=django_user_model.objects.create_user(username='traveler',email='traveler@example.test')
    client.force_login(user)
    today=date(2026,3,1)
    return Trip.objects.create(owner=user,name='Beach',destination='Goa',start=today,end=today+timedelta(days=4),
                               travelers='Asha, Dev, Mira',budget=25000)


def test_maps_preserve_stops_and_transit_segments():
    names=[f'Stop {index} & hotel' for index in range(11)]
    roads=route_segments(names,'walking')
    assert [(start,end) for start,end,_ in roads]==[(1,5),(5,9),(9,11)]
    matched=[]
    for _,_,url in roads:
        query=parse_qs(urlsplit(url).query)
        points=[query['origin'][0],*query.get('waypoints',[''])[0].split('|'),query['destination'][0]]
        points=[value for value in points if value]
        matched.extend(points if not matched else points[1:])
        assert len(url)<=2048
    assert matched==names
    assert len(route_segments(names,'transit'))==10


def test_splits_are_exact_and_deterministic():
    amount=Decimal('100.00')
    assert shares_for(amount,['A','B','C'],'equal',{})=={'A':'33.34','B':'33.33','C':'33.33'}
    assert shares_for(amount,['A','B'],'percent',{'A':'25','B':'75'})=={'A':'25.00','B':'75.00'}
    from django.core.exceptions import ValidationError
    with pytest.raises(ValidationError):
        shares_for(amount,['A','B'],'amount',{'A':'20','B':'70'})


@pytest.mark.django_db
def test_trip_ownership_and_activity_move(client,trip,django_user_model):
    url=reverse('trips:add',args=[trip.pk,'activity'])
    payload={'title':'Beach walk','date':trip.start,'day':trip.start.isoformat(),'category':'outdoor',
             'start_time':'13:00','location':'Candolim','estimated':'150'}
    assert client.post(url,payload).status_code==302
    assert client.post(url,payload|{'title':'Lunch','start_time':'11:00'}).status_code==302
    first,second=trip.activity_set.all()
    assert first.title=='Lunch'
    action=reverse('trips:action',args=[trip.pk])
    client.post(action,{'kind':'activity','action':'up','id':second.pk})
    assert trip.activity_set.first()==second
    other=django_user_model.objects.create_user(username='other',email='other@example.test')
    client.force_login(other)
    assert client.get(reverse('trips:workspace',args=[trip.pk,'overview'])).status_code==404
    assert client.post(action,{'kind':'activity','action':'delete','id':first.pk}).status_code==404


@pytest.mark.django_db
def test_ledger_reversal_and_private_export(client,trip):
    row=Spending.objects.create(trip=trip,title='Transport',category='transport',date=trip.start,amount='100.00',
                                currency='INR',actual=True)
    url=reverse('trips:action',args=[trip.pk])
    for _ in range(2):
        assert client.post(url,{'kind':'spending','action':'link','id':row.pk}).status_code==302
    assert Expense.objects.filter(user=trip.owner).count()==1
    client.post(url,{'kind':'spending','action':'unlink','id':row.pk})
    assert not Expense.objects.filter(user=trip.owner).exists()
    event=Activity.objects.create(trip=trip,title='Café, lunch',day=trip.start,location='Panaji',
                                  booking_reference='SECRET-BOOKING',notes='SECRET-NOTES')
    response=client.get(reverse('trips:event',args=[trip.pk,'activity',event.pk]))
    assert b'DTSTART;VALUE=DATE:20260301' in response.content
    assert 'Café\\, lunch' in response.content.decode()
    assert b'SECRET' not in response.content
    assert b'SECRET' not in client.get(reverse('trips:print',args=[trip.pk])).content


@pytest.mark.django_db
def test_demo_idempotent_and_all_sections_render(client,trip):
    out=StringIO()
    for _ in range(2):
        call_command('seed_trips_demo',user=trip.owner.username,stdout=out)
    assert Trip.objects.filter(owner=trip.owner,demo_key__isnull=False).count()==3
    demo=Trip.objects.get(owner=trip.owner,demo_key='goa')
    for tab in ('overview','itinerary','bookings','budget','packing','places'):
        result=client.get(reverse('trips:workspace',args=[demo.pk,tab]))
        assert result.status_code==200
    assert 'Goa Getaway' in client.get('/trips/').content.decode()
    assert len(active_alerts(trip.owner))>0
    before=TripAlert.objects.count()
    active_alerts(trip.owner)
    assert TripAlert.objects.count()==before
    action=reverse('trips:action',args=[demo.pk])
    for _ in range(2):
        client.post(action,{'action':'template','template':'Road trip'})
    assert demo.packing_set.filter(title='Car charger').count()==1
