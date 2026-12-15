"""The "Import from a web page" box on the new-recipe page."""
import io
import json
import os
import tempfile

import pytest

from recipe_db import create_app, home
from recipe_db.db import get_db
from recipe_scraper import BlockedError

RECIPE_PAGE = (
    '<html><head><link rel="canonical" href="https://www.bbcgoodfood.com/recipes/chilli">'
    '<script type="application/ld+json">' + json.dumps({
        "@type": "Recipe",
        "name": "Bean chilli",
        "recipeIngredient": ["2 onions", "8 oz kidney beans"],
        "recipeInstructions": [{"@type": "HowToStep", "text": "Cook at 350°F."}],
        "recipeYield": "4",
        "keywords": "Vegetarian, Chilli",
    }) + '</script></head></html>'
)


@pytest.fixture
def client():
    """Own app + temporary database, so these tests never touch db.sqlite."""
    db_fd, db_path = tempfile.mkstemp()
    app = create_app()
    app.config.update(TESTING=True, DATABASE=db_path, WTF_CSRF_ENABLED=False)
    with app.app_context():
        with app.open_resource('schema.sql') as f:
            get_db().executescript(f.read().decode('utf8'))
        get_db().execute("INSERT INTO users (username, password, email) VALUES ('t', 'x', 't@x')")
        get_db().commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session['user_id'] = 1
    client.db_path = db_path
    yield client
    os.close(db_fd)
    os.unlink(db_path)


def test_create_page_shows_import_box(client):
    html = client.get('/create').get_data(as_text=True)
    assert 'Import from a web page' in html
    assert 'action="/create/import"' in html


def test_import_requires_login():
    app = create_app()
    app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
    response = app.test_client().post('/create/import', data={'url': 'https://example.com'})
    assert response.headers['Location'] == '/auth/login'


def test_import_from_link_prefills_form(client, monkeypatch):
    def fake_parse(url, public_only):
        assert public_only is True  # the server must not fetch private addresses
        from recipe_scraper import build_recipe
        return build_recipe(RECIPE_PAGE, url=url)
    monkeypatch.setattr(home, 'parse', fake_parse)

    html = client.post('/create/import', data={
        'url': 'https://www.bbcgoodfood.com/recipes/chilli'}).get_data(as_text=True)
    assert 'value="Bean chilli"' in html
    assert '225g (8 oz) kidney beans' in html          # converted to metric
    assert 'Cook at 180C/160C fan/gas 4.' in html
    assert 'value="vegetarian, chilli"' in html
    assert 'Imported from' in html and 'BBC Good Food' in html


def test_import_from_saved_page(client):
    html = client.post('/create/import', content_type='multipart/form-data', data={
        'url': '',
        'page': (io.BytesIO(RECIPE_PAGE.encode()), 'chilli.html'),
    }).get_data(as_text=True)
    assert 'value="Bean chilli"' in html


def test_import_shows_site_errors(client, monkeypatch):
    def blocked(url, public_only):
        raise BlockedError('www.waitrose.com refused the request. Open the page in your browser...')
    monkeypatch.setattr(home, 'parse', blocked)
    html = client.post('/create/import', data={
        'url': 'https://www.waitrose.com/ecom/recipe/x'}).get_data(as_text=True)
    assert 'refused the request' in html


@pytest.mark.parametrize('data, message', [
    ({'url': ''}, 'Paste a recipe link'),
    ({'url': 'not a link'}, 'starting with https://'),
])
def test_import_bad_input(client, data, message):
    assert message in client.post('/create/import', data=data).get_data(as_text=True)


def test_import_refuses_private_addresses(client):
    html = client.post('/create/import', data={'url': 'http://127.0.0.1:5000/'}).get_data(as_text=True)
    assert 'not a public website' in html


def test_saving_imported_recipe_stores_tags_one_per_line(client):
    client.post('/create', data={
        'title': 'Bean chilli', 'ingredients': '2 onions', 'instructions': 'Cook.',
        'tags': 'vegetarian, chilli',
    })
    import sqlite3
    row = sqlite3.connect(client.db_path).execute('SELECT tags FROM recipes').fetchone()
    assert row[0] == 'vegetarian\nchilli'
