"""Local gazetteer for food discovery, derived from GeoNames CC BY data."""
import csv
import gzip
from bisect import bisect_left
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple
from unicodedata import normalize


def key(value):
    return ''.join(c for c in normalize('NFKD', value.casefold()) if c.isalnum())


class Place(NamedTuple):
    id: str
    name: str
    state: str
    country: str
    lat: float
    lon: float
    population: int

    @property
    def label(self):
        return ', '.join(part for part in (self.name, self.state, self.country) if part)


@lru_cache(maxsize=1)
def catalogue():
    by_id = {}
    search_index = []
    dataset = Path(__file__).with_name('data') / 'geonames-places.tsv.gz'
    with gzip.open(dataset, mode='rt', encoding='utf-8', newline='') as stream:
        for identifier, name, ascii_name, state, country, lat, lon, population in csv.reader(stream, delimiter='\t'):
            place = Place(identifier, name, state, country, float(lat), float(lon), int(population))
            by_id[identifier] = place
            search_index.extend((value, identifier) for value in {key(name), key(ascii_name), key(place.label)} if value)
    popular = sorted((p for p in by_id.values() if p.country == 'India'),
                     key=lambda p: -p.population)[:8]
    return by_id, sorted(search_index), popular


def suggestions(query):
    by_id, indexed, popular = catalogue()
    term = key(query)
    if not term:
        return popular
    if len(term) < 2:
        return []
    start = bisect_left(indexed, (term, ''))
    end = bisect_left(indexed, (term + chr(0x10FFFF), ''))
    matches = {identifier: by_id[identifier] for _, identifier in indexed[start:end]}
    return sorted(matches.values(), key=lambda p: (
        term not in (key(p.name), key(p.label)), p.country != 'India', -p.population, p.label
    ))[:12]


def locate(identifier, label):
    by_id, _, _ = catalogue()
    if identifier and (place := by_id.get(identifier)) and (
        not label or key(label) in (key(place.label), key(place.name))
    ):
        return place
    if not label:
        return None
    places = suggestions(label)
    exact = [p for p in places if key(label) in (key(p.name), key(p.label))]
    return exact[0] if len(exact) == 1 or (exact and exact[0].population >= 30000) else None
