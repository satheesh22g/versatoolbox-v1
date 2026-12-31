from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.staticfiles import finders
from django.template.loader import get_template


@pytest.mark.parametrize('route', [
    '/', '/dashboard/', '/qr/', '/panchangam/', '/extract/', '/pdf-extraction/',
    '/convertor/', '/jpgtopdf/', '/pdftojpg/', '/doctopdf/', '/plagiarism/',
    '/marks_calculation/', '/convertor/compare-text/',
    '/generate_recipes/', '/login/', '/about/',
])
def test_public_pages_render_shared_toolbox(client, route):
    response = client.get(route)
    assert response.status_code == 200
    assert b'VERSA.TOOLBOX' in response.content
    assert b'id="appearance"' in response.content


def test_launcher_catalog_matches_dashboard(client):
    home = client.get('/').content
    dashboard = client.get('/dashboard/').content
    assert home.count(b'class="tool-card"') == 12
    assert dashboard.count(b'class="tool-card"') == 12


def test_upload_form_uses_configured_limit_and_csrf(client, settings):
    settings.MAX_UPLOAD_SIZE = 2048
    html = client.get('/jpgtopdf/').content
    assert b'data-limit="2048"' in html
    assert b'name="files"' in html
    assert b' multiple' in html
    assert b'name="csrfmiddlewaretoken"' in html


def test_frontend_templates_compile():
    templates = Path(settings.BASE_DIR).glob('*/templates/*.html')
    for template in templates:
        get_template(template.name)


@pytest.mark.parametrize('asset', ['css/versa.css', 'js/versa.js', 'icons/versa.svg'])
def test_shared_assets_are_discoverable(asset):
    assert finders.find(asset)

@pytest.mark.django_db
def test_contact_staff_control_requires_csrf_and_preserves_message(client):
    from django.contrib.auth import get_user_model
    from django.test import Client
    from django.urls import reverse

    from api.models import ContactMessage

    entry = ContactMessage.objects.create(
        name='Example', email='contact@example.test', subject='Example subject', message='Sample',
    )
    manage = reverse('display_messages')
    mark = reverse('mark_as_read', args=[entry.pk])
    assert client.get(manage).status_code == 302

    browser = Client(enforce_csrf_checks=True)
    staff = get_user_model().objects.create_user(
        'message-reviewer', email='staff@example.test', is_staff=True,
    )
    browser.force_login(staff)
    inbox = browser.get(manage)
    assert inbox.status_code == 200
    assert b'<summary>' in inbox.content
    assert b'jquery' not in inbox.content.lower()
    assert browser.post(mark).status_code == 403
    assert browser.post(mark, HTTP_X_CSRFTOKEN=browser.cookies['csrftoken'].value).status_code == 200
    entry.refresh_from_db()
    assert entry.read


@pytest.mark.parametrize(('template', 'context', 'label'), [
    ('results.html', {'score': 41, 'similarity_score': 70}, 'Good score'),
    ('recipe_list.html', {'detailed_meals': [{'strMeal': 'Sample meal'}]}, 'Sample meal'),
])
def test_result_page_uses_local_components(template, context, label):
    from django.template.loader import render_to_string

    rendered = render_to_string(template, context)
    assert label in rendered
    assert 'css/versa.css' in rendered
    assert 'jquery' not in rendered.lower()
    assert 'bootstrap' not in rendered.lower()



def test_migration_error_shows_setup_page_without_schema_details(client, monkeypatch, db):
    from django.contrib.auth import get_user_model
    from django.db import OperationalError
    from expense_tracker import views

    user = get_user_model().objects.create_user('schema-test', email='schema@example.test')
    client.force_login(user)

    def old_schema(*args, **kwargs):
        raise OperationalError('no such column: expense_tracker_expense.kind')

    monkeypatch.setattr(views, 'totals', old_schema)
    response = client.get('/expenses/')
    assert response.status_code == 503
    assert b'Workspace setup required' in response.content
    assert b'expense_tracker_expense.kind' not in response.content


def test_cricket_and_document_children_are_discoverable(client):
    home = client.get('/').content
    assert b'id="india-cricket"' in home
    assert b'/cricket/' in home
    assert b'id="desktop-nav"' in home
    assert b'id="tool-search"' in home
    assert b'id="shell-search"' not in home
    assert b'id="tool-palette"' not in home
    assert b'aria-label="Staff reports"' not in home
    pdf = client.get('/convertor/pdf/').content
    assert b'id="shell-search"' in pdf
    assert b'id="palette-query"' in pdf
    assert b'id="tool-search"' not in pdf
    assert b'autofocus' not in pdf
    assert b'aria-label="Breadcrumb"' in pdf
    assert b'aria-current="page">PDF organization and optimization' in pdf


@pytest.mark.django_db
@pytest.mark.parametrize('section', ['overview', 'transactions', 'insights', 'planning', 'recurring'])
def test_finance_sections_render(client, section):
    from django.contrib.auth import get_user_model

    client.force_login(get_user_model().objects.create_user('section-test', email='section@example.test'))
    response = client.get('/expenses/', {'section': section})
    assert response.status_code == 200
    assert response.context['section'] == section

@pytest.mark.django_db
def test_usda_starter_food_has_verified_portion_and_weight():
    from calories_tracker.models import Food
    from calories_tracker.nutrition import portion_snapshot

    rice = Food.objects.get(source='USDA FoodData Central #168878')
    assert rice.reference_grams == 100
    assert rice.portion_grams['cup'] == '158'
    assert portion_snapshot(rice, 1, 'cup')['values']['calories'] == '205.400'

@pytest.mark.parametrize('route', [
    '/generate-fake-profile/', '/generate-fake-address/', '/quote-generate/',
    '/mobile_number/', '/ytdownloader/', '/zodiac_sign/', '/image-extraction/', '/text-analyzer/',
])
def test_retired_routes_are_absent_from_navigation(client, route):
    assert client.get(route).status_code == 404
    assert client.post(route).status_code == 404
    for page in ('/', '/dashboard/', '/qr/'):
        assert route.encode() not in client.get(page).content


@pytest.mark.django_db
def test_retained_private_workspaces_open(client, django_user_model):
    client.force_login(django_user_model.objects.create_user(username='workspace-review'))
    for page in ('/expenses/', '/calories/', '/recipes/', '/quizzes/', '/profile/'):
        assert client.get(page).status_code == 200
