import json
import logging
from time import monotonic
from urllib.parse import urlsplit

import requests
from django.shortcuts import render
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .forms import RecipeForm

logger = logging.getLogger(__name__)
RECIPE_SEARCH_URL = 'https://www.themealdb.com/api/json/v1/1/filter.php'
RECIPE_DETAIL_URL = 'https://www.themealdb.com/api/json/v1/1/lookup.php'
MAX_MEAL_DETAILS = 10
REQUEST_TIMEOUT = (3.05, 5)
MAX_RESPONSE_BYTES = 512 * 1024
REQUEST_BUDGET_SECONDS = 18


def _session() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=1,
        connect=1,
        read=0,
        status=1,
        backoff_factor=0.25,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({'GET'}),
        respect_retry_after_header=False,
    )
    session.mount('https://', HTTPAdapter(max_retries=retry))
    return session


def _get_json(session: requests.Session, url: str, params: dict, deadline: float) -> dict:
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise requests.Timeout('Recipe request budget exceeded.')
    timeout = tuple(min(limit, remaining) for limit in REQUEST_TIMEOUT)
    with session.get(url, params=params, timeout=timeout, stream=True, allow_redirects=False) as response:
        response.raise_for_status()
        if response.is_redirect:
            raise ValueError('The recipe service returned an unexpected redirect.')
        payload = bytearray()
        for chunk in response.iter_content(chunk_size=8192):
            if monotonic() > deadline:
                raise requests.Timeout('Recipe request budget exceeded.')
            payload.extend(chunk)
            if len(payload) > MAX_RESPONSE_BYTES:
                raise ValueError('The recipe service response exceeds the permitted size.')
        data = json.loads(payload)
    if not isinstance(data, dict):
        raise ValueError('The recipe service returned invalid data.')
    return data


def _http_url(value):
    if not isinstance(value, str):
        return ''
    try:
        parsed = urlsplit(value)
    except ValueError:
        return ''
    return value if (parsed.scheme in ('http', 'https') and parsed.hostname and not parsed.username
                     and not any(ord(char) < 32 for char in value)) else ''


def generate_recipes(request):
    form = RecipeForm(request.POST if request.method == 'POST' else None)
    if request.method != 'POST' or not form.is_valid():
        return render(request, 'generate_recipes.html', {'form': form})

    ingredient_query = form.cleaned_data['ingredients']
    deadline = monotonic() + REQUEST_BUDGET_SECONDS
    try:
        with _session() as session:
            search_data = _get_json(session, RECIPE_SEARCH_URL, {'i': ingredient_query}, deadline)
            meals = search_data.get('meals') or []
            if not isinstance(meals, list):
                raise ValueError('The recipe service returned invalid meal data.')

            detailed_meals = []
            for meal in meals[:MAX_MEAL_DETAILS]:
                if not isinstance(meal, dict) or not meal.get('idMeal'):
                    continue
                detail_data = _get_json(session, RECIPE_DETAIL_URL, {'i': meal['idMeal']}, deadline)
                details = detail_data.get('meals') or []
                if not isinstance(details, list) or not details or not isinstance(details[0], dict):
                    continue

                detailed_meal = details[0]
                for key in ('strMealThumb', 'strYoutube', 'strSource'):
                    detailed_meal[key] = _http_url(detailed_meal.get(key))
                detailed_meal['ingredients'] = [
                    (detailed_meal.get(f'strIngredient{index}'), detailed_meal.get(f'strMeasure{index}'))
                    for index in range(1, 21)
                    if detailed_meal.get(f'strIngredient{index}')
                ]
                detailed_meals.append(detailed_meal)
    except (requests.RequestException, ValueError) as error:
        logger.warning('Recipe request failed (%s).', type(error).__name__)
        return render(
            request,
            'error.html',
            {'error_message': 'Recipes are unavailable right now. Please try again later.'},
            status=503,
        )

    return render(request, 'recipe_list.html', {'detailed_meals': detailed_meals, 'form': form})
