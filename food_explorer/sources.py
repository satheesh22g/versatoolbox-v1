"""Offline adapter for a bounded OpenStreetMap Overpass JSON extract."""

from decimal import Decimal, InvalidOperation

from .models import Restaurant

ATTRIBUTION='© OpenStreetMap contributors · ODbL'
PILOT=(Decimal('14.6419'),Decimal('77.5506'),Decimal('14.7219'),Decimal('77.6506'))
TAGS={'restaurant':'restaurant','cafe':'cafe','fast_food':'fast_food','food_court':'food_court'}


def osm_listings(payload):
    elements=payload.get('elements')
    if not isinstance(elements,list) or len(elements)>500 or payload.get('remark'):
        raise ValueError('Provide a complete bounded Overpass export with at most 500 elements.')
    south,west,north,east=PILOT
    listings={}
    for element in elements:
        if not isinstance(element,dict):
            continue
        tags=element.get('tags') or {}
        if not isinstance(tags,dict):
            continue
        name=tags.get('name')
        kind=TAGS.get(tags.get('amenity'))
        source_type=element.get('type')
        identifier=element.get('id')
        location=element.get('center',element)
        if not isinstance(name,str) or not name.strip() or not kind or source_type not in (
            'node','way','relation') or type(identifier) is not int or identifier<=0 or not isinstance(location,dict):
            continue
        try:
            lat,lon=(Decimal(str(location[key])) for key in ('lat','lon'))
        except (KeyError,InvalidOperation):
            continue
        if not lat.is_finite() or not lon.is_finite() or not (south<=lat<=north and west<=lon<=east):
            continue
        address=', '.join(str(tags[key]) for key in ('addr:housenumber','addr:street','addr:suburb','addr:city')
                          if isinstance(tags.get(key),str) and tags[key].strip())
        listings[f'{source_type}/{identifier}']={
            'name':name.strip()[:120],'category':kind,'address':address[:240],
            'latitude':lat.quantize(Decimal('.000001')),'longitude':lon.quantize(Decimal('.000001')),
            'attribution':ATTRIBUTION}
    return listings
