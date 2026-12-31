"""Fetch cricket data from ESPN using the platform's trusted HTTPS roots."""
import json
import logging
import re
from urllib.parse import urlsplit

from django.core.cache import cache
from django.http import Http404
from django.shortcuts import render
from django.views.decorators.http import require_safe

logger = logging.getLogger(__name__)
BOARD = 'https://site.api.espn.com/apis/personalized/v2/scoreboard/header'
SUMMARY = 'https://site.web.api.espn.com/apis/site/v2/sports/cricket'
MAX_BYTES = 8 * 1024 * 1024
IDENTIFIER = re.compile(r'[0-9]{1,12}')
OFFICIAL_HOSTS = {'www.espn.in', 'www.espn.com', 'www.espncricinfo.com'}
FEED_HOSTS = {'site.api.espn.com', 'site.web.api.espn.com'}


def _get_json(url, **params):
    import requests

    endpoint = urlsplit(url)
    if (endpoint.scheme != 'https' or endpoint.hostname not in FEED_HOSTS
            or endpoint.username is not None or endpoint.port not in (443, None)):
        raise ValueError('Unexpected cricket provider endpoint')
    data = bytearray()
    with requests.get(url, params=params, timeout=(3, 5), stream=True, allow_redirects=False) as response:
        if response.status_code != 200:
            raise ValueError('Cricket provider unavailable')
        for chunk in response.iter_content(chunk_size=65536):
            if len(data) + len(chunk) > MAX_BYTES:
                raise ValueError('Cricket response too large')
            data.extend(chunk)
    payload = json.loads(data)
    if not isinstance(payload, dict):
        raise ValueError('Unexpected cricket response')
    return payload


def _cached(key, fetch):
    cached = cache.get(key)
    if cached is not None:
        return cached
    try:
        data = fetch()
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        logger.warning('Cricket provider request failed (%s)', type(error).__name__)
        data = cache.get(f'{key}:last')
        if data is not None:
            data = {**data, 'stale': True}
        cache.set(key, data or {}, 15)
        return data or {}
    cache.set(key, data, 40)
    cache.set(f'{key}:last', data, 300)
    return data


def _official_link(event):
    for link in event.get('links', []):
        href = link.get('href', '')
        if 'scorecard' in link.get('rel', []) and urlsplit(href).scheme == 'https':
            if urlsplit(href).hostname in OFFICIAL_HOSTS:
                return href
    return ''


def _stat_value(*values):
    return next((str(value) for value in values if value is not None and value != ''), None)

def _team_score(competitor):
    def meaningful(value):
        if value is None:
            return ''
        text = str(value).strip()
        return text if text.strip('-–— ') else ''

    return meaningful(competitor.get('score')) or ' & '.join(filter(None, (
        meaningful(line.get('score')) for line in competitor.get('linescores', [])
    )))

def _match(event, league_id, series=''):
    status = event.get('fullStatus') or event.get('status') or {}
    if isinstance(status, str):
        status = {'type': {'state': status}}
    status_type = status.get('type') or {}
    teams = []
    for competitor in event.get('competitors', []):
        team = competitor.get('team') or competitor
        teams.append({
            'name': team.get('displayName') or team.get('name'),
            'short': team.get('abbreviation') or team.get('name') or team.get('displayName'),
            'score': _team_score(competitor),
        })
    return {
        'id': str(event.get('id', '')),
        'league_id': league_id,
        'series': series,
        'name': event.get('name') or event.get('shortName'),
        'description': event.get('description'),
        'venue': event.get('location'),
        'state': status_type.get('state'),
        'status': status.get('longSummary') or status.get('summary') or status_type.get('detail') or event.get('summary'),
        'teams': teams,
        'official_url': _official_link(event),
    }


def _board():
    payload = _get_json(BOARD, sport='cricket', region='in', tz='Asia/Calcutta')
    matches = []
    seen = set()
    for sport in payload['sports']:
        for league in sport.get('leagues', []):
            league_id = str(league.get('id', ''))
            if not IDENTIFIER.fullmatch(league_id):
                continue
            for event in league.get('events', []):
                match = _match(event, league_id, league.get('name', ''))
                if IDENTIFIER.fullmatch(match['id']) and match['id'] not in seen and match['name']:
                    matches.append(match)
                    seen.add(match['id'])
    return {'matches': matches}


def _add_roster_innings(innings, rosters, competitors):
    """Fill innings missing from the provider's ready-made matchcards."""
    fallback = {}
    for roster in rosters:
        team = roster.get('team', {}).get('displayName')
        for player in roster.get('roster', []):
            name = player.get('athlete', {}).get('displayName')
            if not name:
                continue
            for line in player.get('linescores', []):
                number = str(line.get('period', ''))
                if not IDENTIFIER.fullmatch(number):
                    continue
                for entry in line.get('linescores', []):
                    stats = {
                        stat['name']: _stat_value(stat.get('displayValue'), stat.get('value'))
                        for category in entry.get('statistics', {}).get('categories', [])
                        for stat in category.get('stats', [])
                        if 'name' in stat
                    }
                    for kind, position in [('batting', 'battingPosition'), ('bowling', 'bowlingPosition')]:
                        rank = str(stats.get(position, ''))
                        if not rank.isdigit() or int(rank) == 0:
                            continue
                        card = fallback.setdefault((number, kind), {
                            'teamName': team, 'inningsNumber': number, 'rows': [],
                        })
                        row = {
                            **stats, 'playerName': name,
                            'dismissal': stats.get('dismissalCard'),
                            'wickets': _stat_value(stats.get('wickets'), stats.get('dismissals')),
                        }
                        card['rows'].append((int(rank), row))

    for competitor in competitors:
        for line in competitor.get('linescores', []):
            number = str(line.get('period', ''))
            card = fallback.get((number, 'batting'))
            if card and line.get('score'):
                card['runs'] = line['score']
    for (number, kind), card in fallback.items():
        card['playerDetails'] = [row for _, row in sorted(card.pop('rows'), key=lambda item: item[0])]
        innings.setdefault(number, {}).setdefault(kind, card)

def _scorecard(league_id, match_id):
    payload = _get_json(
        f'{SUMMARY}/{league_id}/summary', event=match_id, lang='en', region='in',
    )
    header = payload['header']
    competition = next(iter(header.get('competitions') or []), {})
    match = _match({**header, **competition}, league_id)
    info = payload.get('gameInfo') or {}
    venue = info.get('venue') or {}
    match['venue'] = venue.get('fullName') or match['venue']
    note_sources = [competition.get('notes') or [], payload.get('notes') or []]
    notes = [
        item for group in note_sources if isinstance(group, list)
        for item in group if isinstance(item, dict)
        and item.get('type') in {'toss', 'seriesnote', 'matchdays'}
    ]
    innings = {}
    for card in payload.get('matchcards') or []:
        kind = str(card.get('headline', '')).casefold()
        if kind not in {'batting', 'bowling', 'partnerships'}:
            continue
        number = str(card.get('inningsNumber', ''))
        if not IDENTIFIER.fullmatch(number):
            continue
        slot = innings.setdefault(number, {})
        if card.get('playerDetails'):
            slot[kind] = card
    match['official_url'] = match['official_url'] or f'https://www.espncricinfo.com/ci/engine/match/{match_id}.html'
    rosters = payload.get('rosters') or []
    _add_roster_innings(innings, rosters, competition.get('competitors', []))
    for inning in innings.values():
        for kind, fields in (
            ('batting', ('runs', 'ballsFaced', 'fours', 'sixes')),
            ('bowling', ('overs', 'maidens', 'conceded', 'wickets', 'economyRate')),
        ):
            for row in inning.get(kind, {}).get('playerDetails', []):
                for field in fields:
                    row[field] = _stat_value(row.get(field)) or '—'
    return {'match': match, 'innings': [innings[k] for k in sorted(innings, key=int)], 'notes': notes,
            'rosters': rosters,
            'officials': info.get('officials') or []}


@require_safe
def cricket(request):
    board = _cached('cricket:board:v1', _board)
    matches = board.get('matches', [])
    groups = [
        (state, label, [match for match in matches if match['state'] == state], empty)
        for state, label, empty in [
            ('in', 'Live matches', 'No matches in progress.'),
            ('pre', 'Upcoming', 'No upcoming fixtures in this feed.'),
            ('post', 'Recent results', 'No recent results in this feed.'),
        ]
    ]
    return render(request, 'cricket.html', {'groups': groups, 'available': bool(board),
                                            'stale': board.get('stale')})


def _validate_ids(league_id, match_id):
    if not IDENTIFIER.fullmatch(league_id) or not IDENTIFIER.fullmatch(match_id):
        raise Http404


def _commentary_data(league_id, match_id, page):
    from django.utils.html import strip_tags
    from html import unescape

    def fetch(index):
        payload = _get_json(f'{SUMMARY}/{league_id}/playbyplay', event=match_id,
                            page=index, limit=30, lang='en', region='in')
        return payload['commentary']

    data = fetch(page or 1)
    last = int(data.get('pageCount') or 1)
    if page is None and last > 1:
        data = fetch(last)
    current = int(data.get('pageIndex') or 1)
    balls = []
    for item in reversed(data.get('items', [])):
        over = item.get('over') or {}
        detail = unescape(strip_tags(item.get('text') or '')).strip()
        headline = unescape(strip_tags(item.get('shortText') or '')).strip()
        if not headline and not detail:
            continue
        balls.append({'over': over.get('overs'), 'innings': item.get('period'),
                      'headline': headline, 'detail': detail if detail != headline else '',
                      'outcome': (item.get('playType') or {}).get('description')})
    return {'balls': balls, 'older': current - 1 if current > 1 else None,
            'newer': current + 1 if current < last else None}


@require_safe
def cricket_commentary(request, league_id, match_id):
    _validate_ids(league_id, match_id)
    raw_page = request.GET.get('page')
    if raw_page is not None and not re.fullmatch(r'[1-9][0-9]{0,3}', raw_page):
        raise Http404
    page = int(raw_page) if raw_page else None
    data = _cached(f'cricket:comment:v1:{league_id}:{match_id}:{page}',
                   lambda: _commentary_data(league_id, match_id, page))
    response = render(request, 'cricket-commentary.html', {
        **data, 'available': bool(data), 'league_id': league_id, 'match_id': match_id,
    })
    response['Cache-Control'] = 'no-store'
    return response


@require_safe
def cricket_scorecard(request, league_id, match_id):
    _validate_ids(league_id, match_id)
    data = _cached(f'cricket:card:v2:{league_id}:{match_id}', lambda: _scorecard(league_id, match_id))
    partial = request.GET.get('view') == 'live'
    response = render(request, 'cricket-scorecard-body.html' if partial else 'cricket-scorecard.html', {
        **data, 'league_id': league_id, 'match_id': match_id,
        'official_url': f'https://www.espncricinfo.com/ci/engine/match/{match_id}.html',
    }, status=503 if partial and not data else 200)
    if partial:
        response['Cache-Control'] = 'no-store'
    return response

@require_safe
def cricket_india(request):
    board = _cached('cricket:board:v1', _board)
    matches = [
        match for match in board.get('matches', [])
        if not board.get('stale') and match['state'] == 'in'
        and any((team['name'] or '').casefold() in {'india', 'india women'} for team in match['teams'])
    ]
    response = render(request, 'cricket-india.html', {'matches': matches[:2]})
    response['Cache-Control'] = 'no-store'
    return response




