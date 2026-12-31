from datetime import timedelta
from decimal import Decimal
from io import StringIO
from types import SimpleNamespace

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from .models import Rating, Restaurant, Revision, Saved
from .scoring import cards, distance, evidence, index, invalidate, weights


def review(q=5,h=4,v=3,spending=Decimal(100),age=0):
    return SimpleNamespace(quality=q,hygiene=h,value=v,spending=spending,updated_at=timezone.now()-timedelta(days=age))


def test_qhv_recency_confidence_and_spending():
    assert [index(Decimal(x)) for x in ['1','2','3','4','4.5','5']]==[0,25,50,75,Decimal('87.5'),100]
    assert sum(a*b for a,b in zip(map(Decimal,('92.5','77.5','95')),weights((40,40,20))))==87
    today=timezone.localdate()
    assert evidence([],today)['score'] is None
    assert evidence([review()],today)['score'] is None
    result=evidence([review(age=0),review(q=1,age=90),review(q=3,spending=Decimal(200))],today)
    assert result['dimensions'][0]==50
    assert result['ranking'][0]>50
    assert result['price']==(100,100,150,3)
    assert result['confidence']=='Limited feedback'
    assert distance(0,0,0,1)==pytest.approx(111.195,rel=.001)


@pytest.fixture
def item():
    return Restaurant.objects.create(name='Independent Branch',category='restaurant',source='community',status='active',
                                     latitude=Decimal('14.6819'),longitude=Decimal('77.6006'))


@pytest.mark.django_db
def test_preferences_do_not_modify_qhv_and_require_evidence(client,item,django_user_model):
    for number in range(3):
        user=django_user_model.objects.create_user(username=f'reviewer{number}',email=f'r{number}@example.invalid')
        Rating.objects.create(user=user,restaurant=item,quality=5,hygiene=3,value=4,spending=100+number*20)
    base=cards([(item,0)],'balanced',[3,3,3])[0]
    personal=cards([(item,0)],'quality',[3,3,3])[0]
    assert base['rating']['score']==personal['rating']['score']==75
    assert base['personal']!=personal['personal']
    assert not cards([(item,0)],'balanced',[3,3,3],budget=100)
    assert not cards([(item,0)],'balanced',[3,3,3],hygiene=75)
    assert client.get('/food/').status_code==200
    assert client.get(reverse('food:detail',args=[item.pk])).status_code==200


@pytest.mark.django_db
def test_rating_revision_save_and_pending_submission(client,item,django_user_model):
    url=reverse('food:rate',args=[item.pk])
    payload={'quality':'5','hygiene':'4','value':'3','spending':'120','dish':'Tea'}
    assert client.post(url,payload).status_code==302
    user=django_user_model.objects.create_user(username='foodtester',email='foodtester@example.invalid')
    client.force_login(user)
    assert client.post(url,payload).status_code==302
    assert client.post(url,payload).status_code==200
    rating=Rating.objects.get(user=user,restaurant=item)
    Rating.objects.filter(pk=rating.pk).update(updated_at=timezone.now()-timedelta(days=2))
    assert client.post(url,payload|{'quality':'4'}).status_code==302
    assert Rating.objects.filter(user=user,restaurant=item).count()==1
    assert Revision.objects.get(rating=rating).prior['quality']==5
    save=reverse('food:save',args=[item.pk])
    for _ in range(2):
        assert client.post(save).status_code==302
    assert Saved.objects.count()==1
    data={'name':'Independent Branch','latitude':'14.6819','longitude':'77.6006','category':'cafe'}
    assert client.post('/food/submit/',data).status_code==200
    created=client.post('/food/submit/',data|{'latitude':'14.7100'})
    assert created.status_code==302
    assert Restaurant.objects.get(submitted_by=user).status=='pending'
    client.logout()
    assert client.get(created.url).status_code==404


@pytest.mark.django_db
def test_separate_osm_and_demo_datasets(client):
    output=StringIO()
    call_command('import_food_osm',apply=True,stdout=output)
    call_command('import_food_osm',apply=True,stdout=output)
    assert Restaurant.objects.filter(source='osm').count()==7
    assert not Rating.objects.exists()
    call_command('seed_food_explorer_demo',stdout=output)
    call_command('seed_food_explorer_demo',stdout=output)
    assert Restaurant.objects.filter(source='demo').count()==8
    assert not Rating.objects.filter(restaurant__source='osm').exists()
    assert b'Copper Lantern' not in client.get('/food/').content
    assert b'Copper Lantern' in client.get('/food/?dataset=demo').content


@pytest.mark.django_db
def test_trip_and_dining_are_explicit_and_owner_scoped(client,item,django_user_model):
    from uuid import uuid4
    from datetime import date
    from expense_tracker.models import Expense
    from trips.models import Trip, Place

    user=django_user_model.objects.create_user(username='dining',email='dining@example.invalid')
    other=django_user_model.objects.create_user(username='other-dining',email='other-dining@example.invalid')
    trip=Trip.objects.create(owner=user,name='Food trip',destination='Anantapur',start=date(2026,1,1),
                            end=date(2026,1,2),travelers='Demo traveler')
    client.force_login(other)
    trip_url=reverse('food:integration',args=[item.pk,'trip'])
    assert client.post(trip_url,{'trip':trip.pk}).status_code==404
    client.force_login(user)
    for _ in range(2):
        assert client.post(trip_url,{'trip':trip.pk}).status_code==302
    assert Place.objects.filter(trip=trip).count()==1
    dining=reverse('food:integration',args=[item.pk,'dining'])
    receipt=str(uuid4())
    client.post(dining,{'receipt':receipt,'amount':'160'})
    assert not Expense.objects.filter(user=user).exists()
    for _ in range(2):
        assert client.post(dining,{'receipt':receipt,'amount':'160','confirm':'on'}).status_code==302
    assert Expense.objects.get(user=user).amount==Decimal(160)


def test_location_posts_use_coarse_session_cookie_without_query_coordinates(client):
    from django.test import Client
    secure = Client(enforce_csrf_checks=True)
    assert secure.post('/food/location/', {'lat':'14.681904','lon':'77.600600'}).status_code == 403
    response = client.post('/food/location/', {'lat':'14.681904','lon':'77.600600'})
    cookie = response.cookies['versa_food_center']
    assert cookie.value == '14.682,77.601'
    assert cookie['httponly'] and cookie['path'] == '/food/'
    assert not cookie['max-age']
