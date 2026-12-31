"""QHV v1.0: raw display, evidence-adjusted ranking, and spending evidence."""

from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from math import asin, cos, radians, sin, sqrt

from django.core.cache import cache
from django.utils import timezone

from .models import Rating, Restaurant

VERSION = '1.0'
DIMENSIONS = ('quality','hygiene','value')
PRESETS = {
    'balanced': ('Balanced',(40,40,20)), 'quality': ('Best Food',(70,20,10)),
    'hygiene': ('Cleanliness',(20,70,10)), 'value': ('Best Value',(20,20,60)),
    'custom': ('Custom',(40,40,20)),
}
def distance(latitude,longitude,other_latitude,other_longitude):
    a,b,c,d=map(radians,map(float,(latitude,longitude,other_latitude,other_longitude)))
    h=sin((c-a)/2)**2+cos(a)*cos(c)*sin((d-b)/2)**2
    return 6371.0088*2*asin(sqrt(min(1,h)))


def index(average):
    return (Decimal(average)-1)*25


def weights(values):
    values=tuple(Decimal(value) for value in values)
    total=sum(values)
    return tuple(value/total for value in values) if total else (Decimal('.4'),Decimal('.4'),Decimal('.2'))


def percentile(values, part):
    position=Decimal(len(values)-1)*part
    lower=int(position)
    return values[lower]+(values[min(lower+1,len(values)-1)]-values[lower])*(position-lower)


def evidence(reviews, today):
    result={'count':len(reviews),'score':None,'price':None,'confidence':'Not yet rated','trend':None}
    if not reviews:
        return result
    recent=[row for row in reviews if (today-row.updated_at.date()).days<=90]
    confidence='High confidence' if len(reviews)>=15 and len(recent)>=5 else (
        'Moderate confidence' if len(reviews)>=5 and len(recent)>=2 else 'Limited feedback')
    result.update(confidence=confidence,recent=len(recent))
    raw=tuple(index(sum(Decimal(getattr(row,key)) for row in reviews)/len(reviews)) for key in DIMENSIONS)
    if len(reviews)>=3:
        raw=tuple(value.quantize(Decimal('.01')) for value in raw)
        contributions=tuple(a*b for a,b in zip(raw,weights((40,40,20))))
        result.update(dimensions=raw,contributions=contributions,score=sum(contributions))
    decay=[Decimal(str(2**(-max(0,(today-row.updated_at.date()).days)/90))) for row in reviews]
    total=sum(decay)
    result['ranking']=tuple((sum(index(getattr(row,key))*weight for row,weight in zip(reviews,decay))+
                             Decimal(150))/(total+3) for key in DIMENSIONS)
    paid=[row for row in reviews if row.spending is not None and (today-row.updated_at.date()).days<=180]
    if len(paid)>=3:
        values=sorted(row.spending for row in paid)
        result['price']=(percentile(values,Decimal('.25')),percentile(values,Decimal('.5')),
                         percentile(values,Decimal('.75')),len(values))
        result['price_updated']=max(row.updated_at.date() for row in paid)
    older=[row for row in reviews if 90<(today-row.updated_at.date()).days<=180]
    if len(recent)>=5 and len(older)>=5:
        def mean(rows):
            return sum(sum(index(getattr(row,key))*weight for key,weight in zip(DIMENSIONS,weights((40,40,20))))
                       for row in rows)/len(rows)
        result['trend']=mean(recent)-mean(older)
    return result


def nearby(lat,lon,radius,source,query=''):
    from django.db.models import Q
    delta=radius/110
    longitude_delta=delta/max(.01,cos(radians(lat)))
    rows=Restaurant.objects.filter(status='active',latitude__range=(lat-delta,lat+delta),
                                    longitude__range=(lon-longitude_delta,lon+longitude_delta))
    rows=rows.filter(source=source) if source=='demo' else rows.exclude(source__in=('demo','google'))
    if query:
        rows=rows.filter(Q(name__icontains=query)|Q(address__icontains=query)|Q(category__icontains=query))
    # Anantapur-oriented pilot, capped before scoring.
    rows=list(rows.order_by('name','pk')[:251])
    capped=len(rows)>250
    return [(row,km) for row in rows[:250] if (km:=distance(lat,lon,row.latitude,row.longitude))<=radius],capped


def evidence_key(pk, today):
    return f'food-qhv:{VERSION}:{today}:{pk}'


def invalidate(pk):
    cache.delete(evidence_key(pk, timezone.localdate()))


def cached_evidence(locations):
    today=timezone.localdate()
    keys={row.pk:evidence_key(row.pk,today) for row,_ in locations}
    stored=cache.get_many(keys.values())
    missing=[pk for pk,key in keys.items() if key not in stored]
    grouped=defaultdict(list)
    if missing:
        for rating in Rating.objects.filter(restaurant_id__in=missing,visible=True).only(
            'restaurant_id','quality','hygiene','value','spending','updated_at'
        ).iterator(chunk_size=1000):
            grouped[rating.restaurant_id].append(rating)
        calculated={keys[pk]:evidence(grouped[pk],today) for pk in missing}
        cache.set_many(calculated,timeout=180)
        stored.update(calculated)
    return {pk:stored[key] for pk,key in keys.items()}


def cards(locations, preset, custom, budget=None, hygiene=None):
    aggregates=cached_evidence([(item, km) for item, km in locations if not item._state.adding])
    factors=weights(custom if preset=='custom' else PRESETS[preset][1])
    explanations={'balanced':'Balanced community feedback', 'quality':'Ranked for food quality',
                  'hygiene':'Ranked for observed cleanliness','value':'Ranked for value for money','custom':'Ranked for your priorities'}
    result=[]
    for restaurant,km in locations:
        rating=dict(aggregates[restaurant.pk]) if restaurant.pk in aggregates else evidence([], timezone.localdate())
        if budget is not None and (not rating['price'] or rating['price'][2]>budget):
            continue
        if hygiene is not None and (rating['score'] is None or rating['dimensions'][1]<hygiene):
            continue
        score=sum(a*b for a,b in zip(rating.get('ranking',(0,0,0)),factors))
        result.append({'restaurant':restaurant,'km':km,'rating':rating,'personal':score,
                       'reason':explanations[preset] if rating['score'] is not None else rating['confidence']})
    return sorted(result,key=lambda row:(row['rating']['score'] is None,-row['personal'],row['km'] or 0,
                                       row['restaurant'].name.casefold(),str(row['restaurant'].pk)))


def alternatives(current,candidates):
    if not current['rating'].get('dimensions'):
        return []
    base=current['rating']
    candidates=[row for row in candidates if row['restaurant'].pk!=current['restaurant'].pk and row['rating']['score'] is not None]
    def dominates(left,right):
        a,b=left['rating'],right['rating']
        if not a['price'] or not b['price']:
            return False
        first=(*a['dimensions'],-a['price'][1],-left['km'])
        second=(*b['dimensions'],-b['price'][1],-right['km'])
        return all(x>=y for x,y in zip(first,second)) and any(x>y for x,y in zip(first,second))

    candidates=[row for row in candidates if not any(dominates(other,row) for other in candidates if other is not row)]
    output=[]
    chosen=set()
    for label,field in (('Better food quality',0),('Higher hygiene rating',1),('Lower estimated spending',2)):
        choices=[]
        for row in candidates:
            rating=row['rating']
            if field==2:
                if not base['price'] or not rating['price']:
                    continue
                improvement=base['price'][1]-rating['price'][1]
            else:
                improvement=rating['dimensions'][field]-base['dimensions'][field]
            if improvement>0 and row['restaurant'].pk not in chosen:
                choices.append((improvement,row))
        if choices:
            gain,row=max(choices,key=lambda option:option[0])
            chosen.add(row['restaurant'].pk)
            price_delta=row['rating']['price'][1]-base['price'][1] if row['rating']['price'] and base['price'] else None
            output.append((label,row,gain,'INR' if field==2 else 'points',price_delta,row['km']-current['km']))
    return output
