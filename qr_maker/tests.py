def test_cricket_board_and_india_widget(client, monkeypatch):
    from django.core.cache import cache
    from qr_maker import cricket_views

    cache.clear()
    monkeypatch.setattr(cricket_views, '_board', lambda: {'matches': [
        {'id': '12', 'league_id': '34', 'name': 'India v New Zealand', 'state': 'in',
         'teams': [{'name': 'India', 'short': 'IND', 'score': '125/2'}]},
        {'id': '13', 'league_id': '34', 'name': 'India v England', 'state': 'post',
         'teams': [{'name': 'India', 'short': 'IND', 'score': '240/7'}]},
        {'id': '14', 'league_id': '34', 'name': 'India A v England', 'state': 'in',
         'teams': [{'name': 'India A', 'short': 'IND-A', 'score': '140/2'}]},
    ]})
    try:
        board = client.get('/cricket/')
        widget = client.get('/cricket/india-live/')
        assert b'Live matches' in board.content
        assert b'Recent results' in board.content
        assert b'IND 125/2' in widget.content
        assert b'240/7' not in widget.content
        assert b'IND-A' not in widget.content
        assert b'/cricket/34/12/' in widget.content
    finally:
        cache.clear()


def test_cricket_scorecard_recovers_earlier_innings(client, monkeypatch):
    from django.core.cache import cache
    from qr_maker import cricket_views

    cache.clear()
    payload = {
        'header': {'name': 'India v New Zealand', 'competitions': [{
            'id': '98', 'competitors': [{
                'team': {'displayName': 'New Zealand'}, 'score': '215/7',
                'linescores': [{'period': 1, 'score': '215/7'}],
            }],
        }]},
        'matchcards': [{'inningsNumber': '2', 'headline': 'Batting', 'teamName': 'India',
                        'playerDetails': [{'playerName': 'Sample Batter', 'runs': '60'}]}],
        'rosters': [{'team': {'displayName': 'New Zealand'}, 'roster': [{
            'athlete': {'displayName': 'Earlier Batter'},
            'linescores': [{'period': 1, 'linescores': [{'statistics': {'categories': [{'stats': [
                {'name': 'battingPosition', 'displayValue': '1'},
                {'name': 'runs', 'displayValue': '44'},
            ]}]}}]}],
        }]}],
        'gameInfo': {'venue': {'fullName': 'Sample Ground'}},
    }
    monkeypatch.setattr(cricket_views, '_get_json', lambda *args, **kwargs: payload)
    try:
        response = client.get('/cricket/76/98/')
        assert response.status_code == 200
        assert b'Earlier Batter' in response.content
        assert b'Sample Batter' in response.content
        assert b'Sample Ground' in response.content
        assert 'Innings 1' in response.content.decode().split('Innings 2')[0]
        assert client.get('/cricket/invalid/98/').status_code == 404
    finally:
        cache.clear()


def test_cricket_commentary_opens_latest_page_and_strips_provider_markup(client, monkeypatch):
    from django.core.cache import cache
    from qr_maker import cricket_views

    calls = []

    def feed(url, **kwargs):
        page = kwargs['page']
        calls.append(page)
        return {'commentary': {'pageCount': 3, 'pageIndex': page, 'items': [
            {'period': 2, 'over': {'overs': '19.1'}, 'shortText': 'First delivery',
             'text': '<strong>One run</strong>'},
            {'period': 2, 'over': {'overs': '19.2'}, 'shortText': 'Latest delivery'},
        ]}}

    cache.clear()
    monkeypatch.setattr(cricket_views, '_get_json', feed)
    try:
        response = client.get('/cricket/23/99/commentary/')
        assert response.status_code == 200
        assert calls == [1, 3]
        assert response.content.index(b'Latest delivery') < response.content.index(b'First delivery')
        assert b'<strong>One run</strong>' not in response.content
        assert b'One run' in response.content
        assert b'?page=2' in response.content
        assert client.get('/cricket/23/99/commentary/?page=0').status_code == 404
    finally:
        cache.clear()


def test_cricket_refresh_returns_live_fragment_with_zero_and_fallback_total(client, monkeypatch):
    from django.core.cache import cache
    from qr_maker import cricket_views

    cache.clear()
    monkeypatch.setattr(cricket_views, '_get_json', lambda *args, **kwargs: {
        'header': {'name': 'India v England', 'competitions': [{
            'id': '99', 'status': {'type': {'state': 'in'}},
            'competitors': [
                {'team': {'name': 'India'}, 'linescores': [{'score': '45/2'}]},
                {'team': {'name': 'England'}, 'score': 0},
            ],
        }]},
        'matchcards': [{'headline': 'Batting', 'inningsNumber': 1, 'teamName': 'India',
                        'playerDetails': [{'playerName': 'Example batter', 'runs': 0}]}],
    })
    try:
        response = client.get('/cricket/23/99/?view=live')
        assert response.status_code == 200
        assert response['Cache-Control'] == 'no-store'
        assert b'data-match-state="in"' in response.content
        assert b'45/2' in response.content
        assert b'<td>0</td>' in response.content
        assert b'<!doctype html>' not in response.content.lower()
    finally:
        cache.clear()



def test_cricket_board_omits_empty_scores_and_all_upcoming_totals(client, monkeypatch):
    from django.core.cache import cache
    from qr_maker import cricket_views

    def match(match_id, state, score):
        return {'id': match_id, 'league_id': '12', 'name': f'Match {match_id}', 'status': '',
                'state': state, 'teams': [{'name': 'India', 'score': score}]}

    cache.clear()
    monkeypatch.setattr(cricket_views, '_board', lambda: {'matches': [
        match('30', 'in', ''), match('31', 'pre', '12345/6'), match('32', 'post', '157/4'),
    ]})
    try:
        html = client.get('/cricket/').content
        assert all(label in html for label in (b'Live matches', b'Upcoming', b'Recent results'))
        assert b'12345/6' not in html
        assert b'157/4' in html
        assert html.count(b'class="cricket-team-score"') == 1
        assert cricket_views._team_score({'score': '- -'}) == ''
        assert cricket_views._team_score({'score': 0}) == '0'
    finally:
        cache.clear()

def test_qr_studio_previews_real_png_and_svg_without_attachment(client):
    from base64 import b64decode
    from io import BytesIO
    import re

    from PIL import Image

    result = client.post('/qr/', {'url': 'https://example.test', 'kind': 'url', 'size': 256})
    assert result.status_code == 200
    assert 'Content-Disposition' not in result
    encoded = re.search(rb'data:image/png;base64,([A-Za-z0-9+/=]+)', result.content)[1]
    with Image.open(BytesIO(b64decode(encoded))) as image:
        assert image.size == (256, 256)
        assert set(image.getdata()) == {(0, 0, 0), (255, 255, 255)}
    assert b'download="versa-qr.svg"' in result.content
    assert 'no-store' in result['Cache-Control']


def test_qr_wifi_payload_escapes_reserved_characters():
    from qr_maker.qr_studio import StudioForm

    form = StudioForm({'kind': 'wifi', 'url': 'Home;Network', 'secondary': 'p:a',
                       'security': 'WPA', 'foreground': '#000000', 'background': '#ffffff',
                       'size': 320, 'correction': 'M'})
    assert form.is_valid(), form.errors
    assert form.cleaned_data['payload'] == r'WIFI:T:WPA;S:Home\;Network;P:p\:a;;'

