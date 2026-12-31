from datetime import timedelta
from decimal import Decimal
import re
from uuid import uuid4
from urllib.parse import quote, unquote

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.core.paginator import Paginator
from django.db import OperationalError, ProgrammingError, transaction
from django.http import HttpResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from expense_tracker.models import Expense
from trips.models import Activity, Place, Trip
from trips.services import map_link
from .forms import DiningForm, DiscoverForm, Feedback, Submission
from . import geography, google_places
from .models import DiningReceipt, Rating, Report, Restaurant, Revision, Saved
from .scoring import DIMENSIONS, PRESETS, VERSION, alternatives, cards, distance, invalidate, nearby


def preferences(request):
    incoming=request.GET.copy()
    if 'city' not in incoming and request.COOKIES.get('food_city'):
        incoming['city']=unquote(request.COOKIES['food_city'][:1500])[:160]
        incoming['place']=request.COOKIES.get('food_place','')[:15]
    center=request.COOKIES.get('versa_food_center','')[:32].split(',')
    if 'lat' not in incoming and 'lon' not in incoming and len(center)==2:
        incoming.update({'lat':center[0],'lon':center[1]})
    form=DiscoverForm(incoming)
    valid=form.is_valid()
    data=form.cleaned_data if valid else {}
    selected=data.get('city','')
    city=selected or 'Anantapur'
    place=geography.locate(data.get('place'), city)
    lat,lon=(place.lat,place.lon) if place else (None,None)
    if data.get('lat') is not None and data.get('lon') is not None:
        lat,lon=map(float,(data['lat'],data['lon']))
    chosen=data.get('preset') or request.COOKIES.get('food_preset','balanced')
    if chosen not in PRESETS:
        chosen='balanced'
    opts={'city':city,'location_label':place.label if place else city, 'place_id':place.id if place else '',
          'confirmed':bool(selected or data.get('lat') is not None),
          'lat':lat,'lon':lon,'radius':data.get('radius') or 5,'preset':chosen,
          'weights':[3 if data.get(key) is None else data[key] for key in DIMENSIONS],
          'budget':data.get('custom_budget') if data.get('budget')=='custom' else
                   Decimal(data['budget']) if data.get('budget') else None,
          'hygiene':data.get('min_hygiene'),'query':data.get('q',''),
          'source':'demo' if request.GET.get('dataset')=='demo' else 'live'}
    params=request.GET.copy()
    params.pop('page',None)
    params.pop('lat',None)
    params.pop('lon',None)
    return form,opts,params.urlencode()


@require_safe
def locations(request):
    query=request.GET.get('q', '').strip()[:160]
    return JsonResponse({'locations': [{'id': place.id, 'label': place.label}
                                      for place in geography.suggestions(query)]})


def decorate(row,params,saves=()):
    item=row['restaurant']
    # Use the address's trailing locality components without guessing a location.
    parts = [part.strip() for part in item.address.split(',') if part.strip()]
    if parts and parts[-1].casefold() == 'india':
        parts.pop()
        if len(parts) > 2 and re.search(r'\b\d{6}$', parts[-1]):
            parts.pop()
    row['locality'] = parts[-1] if len(parts) > 1 and len(parts[-1]) <= 42 else ''
    if item.source == 'google':
        row.update(map=map_link('search',query='restaurant',query_place_id=item.external_id),
                   directions=map_link('dir',destination='restaurant',destination_place_id=item.external_id))
        if item._state.adding:
            row['selection']=google_places.selection(item.external_id)
    else:
        query=f'{item.latitude},{item.longitude}'
        row.update(map=map_link('search',query=query),directions=map_link('dir',destination=query))
    if not item._state.adding:
        row['detail']=reverse('food:detail',args=[item.pk])+('?' + params if params else '')
    row['saved']=item.pk in saves
    rating=row['rating']
    rating['bars']=list(zip(DIMENSIONS,rating.get('dimensions',()),rating.get('contributions',())))
    return row


def google_display(item, data):
    item.name = data['name']
    item.address = data['address']
    item.category = data['category']
    item.provider_attributions = data['attributions']
    return item


def google_details(request, item):
    if not google_places.enabled() or item.source != 'google':
        return item
    try:
        return google_display(item, google_places.details(request, item.external_id))
    except google_places.PlacesUnavailable:
        return item


def google_results(request, form, opts, needs_center, saved_ids):
    if opts['source'] == 'demo':
        return [], ''
    saved = request.GET.get('saved') == '1'
    if saved:
        locations = [(item, None) for item in Restaurant.objects.filter(
            pk__in=saved_ids, source='google', status='active')[:60]]
    elif not google_places.enabled():
        return [], 'Google Places is off. Browse the local catalogue or open Google Maps.'
    elif needs_center or not form.is_valid() or request.GET.get('page'):
        return [], ''
    elif not opts['confirmed'] and not opts['query']:
        return [], 'Choose a location or submit a restaurant search to see Google Maps results.'
    else:
        try:
            results = google_places.search(request, opts['lat'], opts['lon'], opts['radius'],
                                          opts['query'], opts['location_label'])
        except google_places.PlacesUnavailable as error:
            return [], str(error)
        existing = {item.external_id: item for item in Restaurant.objects.filter(
            source='google', external_id__in=[result['id'] for result in results])}
        locations = []
        for result in results:
            item = existing.get(result['id']) or Restaurant(
                external_id=result['id'], source='google', status='active')
            if item.status == 'active':
                locations.append((google_display(item, result), None))
    filters = () if request.headers.get('X-Food-Discovery') == '1' else (opts['budget'], opts['hygiene'])
    rows = cards(locations, opts['preset'], opts['weights'], *filters)
    rows = [decorate(row, '', saved_ids) for row in rows]
    return rows, '' if rows or saved else 'No Google Maps listings match these selections.'


@login_required
@require_POST
def select_google(request):
    if not google_places.enabled():
        raise Http404
    try:
        place_id = google_places.selected_id(request.POST.get('selection', ''))
    except signing.BadSignature:
        messages.error(request, 'This restaurant selection expired. Search again to refresh it.')
        return redirect('food:home')
    try:
        item, _ = Restaurant.objects.get_or_create(source='google', external_id=place_id, defaults={
            'name': 'Google Maps listing', 'category': 'other', 'status': 'active',
        })
    except OperationalError:
        return HttpResponse('Restaurant selection is busy. Try again shortly.', status=503)
    if item.status != 'active':
        raise Http404
    action = request.POST.get('action')
    if action == 'save':
        Saved.objects.get_or_create(user=request.user, restaurant=item)
    if request.headers.get('X-Food-Experience') == '1':
        return JsonResponse({'rate_url': reverse('food:rate', args=[item.pk]),
                             'save_url': reverse('food:save', args=[item.pk])})
    return redirect('food:rate' if action == 'rate' else 'food:detail', pk=item.pk)


def unrated_setup(error):
    text=str(error).lower()
    return 'food_explorer_' in text and ('no such table' in text or 'does not exist' in text)


@require_POST
def location_center(request):
    """Keep only a coarse center in a browser session cookie, outside access URLs."""
    response=JsonResponse({'updated':True})
    response['Cache-Control']='private, no-store'
    if request.POST.get('clear')=='1':
        response.delete_cookie('versa_food_center',path='/food/',samesite='Lax')
        return response
    form=DiscoverForm({'lat':request.POST.get('lat'),'lon':request.POST.get('lon')})
    if not form.is_valid() or form.cleaned_data.get('lat') is None:
        return JsonResponse({'error':'Enter valid latitude and longitude.'},status=400)
    lat,lon=(form.cleaned_data[key].quantize(Decimal('.001')) for key in ('lat','lon'))
    response.set_cookie('versa_food_center',f'{lat},{lon}',path='/food/',httponly=True,
                        secure=request.is_secure(),samesite='Lax')
    return response


@require_safe
def discovery(request):
    form,opts,params=preferences(request)
    requested_city=request.GET.get('city','')[:120]
    needs_center = opts['lat'] is None and not google_places.enabled()
    try:
        locations,capped=([],False) if opts['lat'] is None else nearby(
            opts['lat'],opts['lon'],opts['radius'],opts['source'],opts['query'])
        filters = () if request.headers.get('X-Food-Discovery') == '1' else (opts['budget'], opts['hygiene'])
        rows=cards(locations,opts['preset'],opts['weights'],*filters)
        saved_ids=set()
        if request.user.is_authenticated:
            saved_ids=set(Saved.objects.filter(user=request.user).values_list('restaurant_id',flat=True))
        if request.GET.get('saved')=='1':
            rows=[row for row in rows if row['restaurant'].pk in saved_ids]
        page=Paginator(rows,12).get_page(request.GET.get('page'))
        for row in page:
            decorate(row,params,saved_ids)
        places, places_notice = google_results(request, form, opts, needs_center, saved_ids)
    except (OperationalError,ProgrammingError) as error:
        if not unrated_setup(error):
            raise
        return render(request,'food/setup.html',status=503)
    quick=[]
    for key,(label,_) in PRESETS.items():
        query=request.GET.copy()
        query.pop('page',None)
        query.pop('lat',None)
        query.pop('lon',None)
        query['preset']=key
        if key!='custom':
            quick.append((key,label,query.urlencode()))
    response=render(request,'food/discovery.html',{'page':page,'form':form,'opts':opts,
        'params':params,'quick':quick,'capped':capped,'version':VERSION,
        'places':places,'places_notice':places_notice,
        'external':map_link('search',query=f'restaurants near {requested_city if needs_center else opts["city"]}'),
        'needs_center':needs_center,'requested_city':requested_city,
        'trip_id':request.GET.get('trip','') if request.GET.get('trip','').isdigit() else ''})
    response.set_cookie('food_preset',opts['preset'],max_age=31536000,samesite='Lax',secure=request.is_secure())
    if request.GET.get('city') and form.is_valid():
        response.set_cookie('food_city',quote(opts['city']),path='/food/',httponly=True,samesite='Lax',secure=request.is_secure())
        response.set_cookie('food_place',opts['place_id'],path='/food/',httponly=True,samesite='Lax',secure=request.is_secure())
    response['Cache-Control']='private, no-store'
    response['Referrer-Policy']='same-origin'
    return response


@require_safe
def detail(request,pk):
    item=get_object_or_404(Restaurant,pk=pk)
    if item.status=='merged' and item.merged_into_id:
        return redirect('food:detail',pk=item.merged_into_id)
    if item.status!='active' and not (request.user.is_authenticated and
            (request.user.is_staff or item.submitted_by_id==request.user.pk)):
        raise Http404
    _,opts,params=preferences(request)
    source='demo' if item.source=='demo' else 'live'
    locations,_=([],False) if item.source=='google' or opts['lat'] is None else nearby(opts['lat'],opts['lon'],opts['radius'],source)
    candidates=cards(locations,opts['preset'],opts['weights'],opts['budget'],opts['hygiene'])
    km=None if item.source=='google' or opts['lat'] is None else distance(opts['lat'],opts['lon'],item.latitude,item.longitude)
    google_details(request, item)
    current=cards([(item,km)],opts['preset'],opts['weights'])[0]
    saved=request.user.is_authenticated and Saved.objects.filter(user=request.user,restaurant=item).exists()
    decorate(current,params,(item.pk,) if saved else ())
    related=alternatives(current,candidates) if source==opts['source'] else []
    for _,row,*_ in related:
        decorate(row,params)
    trips=None
    if request.user.is_authenticated and item.source!='demo':
        try:
            trips=list(Trip.objects.filter(owner=request.user,archived=False)[:30])
        except (OperationalError,ProgrammingError) as error:
            if 'trips_trip' not in str(error).lower() or not ('does not exist' in str(error).lower() or 'no such table' in str(error).lower()):
                raise
    feedback=Rating.objects.filter(restaurant=item,visible=True).order_by('-updated_at')[:8]
    response=render(request,'food/detail.html',{'row':current,'related':related,'trips':trips,'feedback':feedback,
                                            'dining':DiningForm(initial={'receipt':uuid4()}),'version':VERSION})
    response['Cache-Control']='private, no-store'
    response['Referrer-Policy']='same-origin'
    return response


@login_required
@require_http_methods(['GET','POST'])
def submit(request):
    form=Submission(request.POST if request.method=='POST' else None)
    if form.is_valid():
        data=form.cleaned_data
        nearby_matches=Restaurant.objects.filter(name__iexact=data['name']).exclude(status__in=('closed','merged')).exclude(source='demo')
        if any(distance(data['latitude'],data['longitude'],item.latitude,item.longitude)<.1 for item in nearby_matches[:50]):
            form.add_error('name','A restaurant with this name is already listed or pending within 100 metres.')
        else:
            item=form.save(commit=False)
            item.submitted_by=request.user
            item.source='community'
            item.attribution='Community submission'
            item.save()
            messages.success(request,'Restaurant submitted for moderation.')
            return redirect('food:detail',pk=item.pk)
    return render(request,'food/form.html',{'heading':'Submit a restaurant','form':form})


@login_required
@require_http_methods(['GET','POST'])
def rate(request,pk):
    item=get_object_or_404(Restaurant,pk=pk,status='active')
    inline=request.headers.get('X-Food-Experience')=='1'
    prior=Rating.objects.filter(user=request.user,restaurant=item).first()
    form=Feedback(request.POST if request.method=='POST' else None,instance=prior,
                  initial={key:None for key in DIMENSIONS})
    saved=False
    if form.is_valid():
        now=timezone.now()
        with transaction.atomic():
            get_user_model().objects.select_for_update().get(pk=request.user.pk)
            existing=Rating.objects.filter(user=request.user,restaurant=item).first()
            revisions=Revision.objects.filter(rating__user=request.user,created_at__gte=now-timedelta(days=1)).count()
            recent=Rating.objects.filter(user=request.user,updated_at__gte=now-timedelta(days=1)).count()
            if existing and existing.updated_at>=now-timedelta(hours=12):
                form.add_error(None,'You can revise this rating 12 hours after your last submission.')
            elif recent+revisions>=8:
                form.add_error(None,'Daily rating limit reached. Try again tomorrow.')
            else:
                data=form.cleaned_data
                if existing:
                    Revision.objects.create(rating=existing,prior={key:str(getattr(existing,key)) if key=='spending' and
                        existing.spending is not None else getattr(existing,key) for key in (*DIMENSIONS,'spending','dish','again')})
                    for key,value in data.items():
                        if key not in ('dish','again') or key in request.POST:
                            setattr(existing,key,value)
                    existing.save()
                else:
                    Rating.objects.create(restaurant=item,user=request.user,**data)
                invalidate(item.pk)
                transaction.on_commit(lambda: invalidate(item.pk))
                saved=True
    if saved:
        if not inline:
            return redirect('food:detail',pk=pk)
        row=decorate(cards([(item,None)],'balanced',(3,3,3))[0],'')
        response=JsonResponse({'metrics':render_to_string('food/card_metrics.html',{'row':row})})
        response['Cache-Control']='private, no-store'
        return response
    if not inline and request.method=='GET':
        google_details(request,item)
    response=render(request,'food/experience_form.html' if inline else 'food/rate.html',{'item':item,'form':form},
                    status=422 if inline and request.method=='POST' else 200)
    response['Cache-Control']='private, no-store'
    response['Referrer-Policy']='same-origin'
    return response


@login_required
@require_POST
def save(request,pk):
    item=get_object_or_404(Restaurant,pk=pk,status='active')
    if request.POST.get('action')=='remove':
        Saved.objects.filter(user=request.user,restaurant=item).delete()
    else:
        Saved.objects.get_or_create(user=request.user,restaurant=item)
    if request.headers.get('X-Food-Experience')=='1':
        return JsonResponse({'saved':request.POST.get('action')!='remove'})
    return redirect('food:detail',pk=pk)


@login_required
@require_POST
def report(request,pk):
    item=get_object_or_404(Restaurant,pk=pk,status='active')
    reason=request.POST.get('reason','').strip()
    rating_id=request.POST.get('rating')
    rating=get_object_or_404(Rating,pk=rating_id,restaurant=item,visible=True) if rating_id and rating_id.isascii() and rating_id.isdecimal() and len(rating_id)<12 else None
    if not 5<=len(reason)<=320:
        messages.error(request,'Describe the issue in 5 to 320 characters.')
    elif Report.objects.filter(user=request.user,created_at__gte=timezone.now()-timedelta(days=1)).count()>=5:
        messages.error(request,'Daily reporting limit reached.')
    else:
        Report.objects.get_or_create(user=request.user,restaurant=item,rating=rating,resolved=False,defaults={'reason':reason})
        messages.success(request,'Report sent for moderation.')
    return redirect('food:detail',pk=pk)


@login_required
@require_POST
def integration(request,pk,kind):
    item=get_object_or_404(Restaurant,pk=pk,status='active')
    if item.source=='demo':
        return HttpResponse('Fictional restaurants cannot be transferred to other workspaces.',status=400)
    if kind=='dining':
        form=DiningForm(request.POST)
        if not form.is_valid():
            messages.error(request,'Enter the amount paid and explicitly confirm the expense.')
        else:
            with transaction.atomic():
                receipt, created=DiningReceipt.objects.get_or_create(
                    pk=form.cleaned_data['receipt'],defaults={'user':request.user,'restaurant':item})
                if receipt.user_id!=request.user.pk or receipt.restaurant_id!=item.pk:
                    raise Http404
                if created:
                    receipt.expense=Expense.objects.create(user=request.user,amount=form.cleaned_data['amount'],
                        currency='INR',date=timezone.localdate(),category='Dining',description=item.name)
                    receipt.save(update_fields=['expense'])
                    messages.success(request,'Dining expense recorded.')
                else:
                    messages.info(request,'This expense submission has already been handled.')
    elif kind=='trip':
        value=request.POST.get('trip','')
        if not value.isascii() or not value.isdecimal() or len(value)>12:
            raise Http404
        trip=get_object_or_404(Trip,pk=int(value),owner=request.user,archived=False)
        google=item.source=='google'
        coords='' if google else f'{item.latitude},{item.longitude}'
        title='Dining stop' if google else item.name
        map_url=map_link('search',query='restaurant',query_place_id=item.external_id) if google else ''
        identity={'map_url':map_url} if google else {'coordinates':coords}
        selected=request.POST.get('day','')
        if selected:
            from django.utils.dateparse import parse_date
            try:
                day=parse_date(selected)
            except ValueError:
                day=None
            if not day or not trip.start<=day<=trip.end:
                messages.error(request,'Choose a day within the trip.')
                return redirect('food:detail',pk=pk)
            Activity.objects.get_or_create(trip=trip,day=day,title=title,**identity,
                defaults={'location':'' if google else item.name,'address':item.address,'category':'food',
                          'position':trip.activity_set.filter(day=day).count()+1})
            return redirect(reverse('trips:workspace',args=[trip.pk,'itinerary'])+f'?day={day.isoformat()}')
        Place.objects.get_or_create(trip=trip,title=title,**identity,
            defaults={'location':'' if google else item.name,'address':item.address,'category':'food'})
        return redirect('trips:workspace',pk=trip.pk,section='places')
    else:
        raise Http404
    return redirect('food:detail',pk=pk)


@require_safe
def methodology(request):
    return render(request,'food/methodology.html',{'version':VERSION})
