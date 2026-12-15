"""The "Import from a web page" box on the Add recipe page."""
import io
import json

import pytest

from recipe_db import recipes
from recipe_db.db import get_db
from recipe_scraper import BlockedError, build_recipe

RECIPE_PAGE = (
    '<html><head><link rel="canonical" href="https://www.bbcgoodfood.com/recipes/chilli">'
    '<script type="application/ld+json">' + json.dumps({
        "@type": "Recipe",
        "name": "Bean chilli",
        "recipeIngredient": ["2 onions", "8 oz kidney beans"],
        "recipeInstructions": [{"@type": "HowToStep", "text": "Cook at 350°F."}],
        "recipeYield": "4",
        "prepTime": "PT15M",
        "cookTime": "PT1H10M",
        "keywords": "Vegetarian, Chilli",
    }) + '</script></head></html>'
)


@pytest.fixture
def fake_fetch(monkeypatch):
    def fake_parse(url, public_only):
        assert public_only is True  # the server must not fetch private addresses
        return build_recipe(RECIPE_PAGE, url=url)
    monkeypatch.setattr(recipes, "parse_recipe_page", fake_parse)


def test_add_page_shows_import_box(client, auth):
    auth.login()
    html = client.get("/recipes/new").get_data(as_text=True)
    assert "Import from a web page" in html
    assert 'action="/recipes/new/import"' in html


def test_edit_page_has_no_import_box(client, auth):
    auth.login()
    assert "Import from a web page" not in client.get("/recipes/1/edit").get_data(as_text=True)


def test_import_requires_login(client):
    response = client.post("/recipes/new/import", data={"url": "https://example.com"})
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_import_from_link_prefills_form(client, auth, fake_fetch):
    auth.login()
    html = client.post("/recipes/new/import", data={
        "url": "https://www.bbcgoodfood.com/recipes/chilli"}).get_data(as_text=True)
    assert 'value="Bean chilli"' in html
    assert "225g (8 oz) kidney beans" in html             # converted to metric
    assert "Cook at 180C/160C fan/gas 4." in html
    assert 'id="prep_minutes" min="0" value="15"' in html
    assert 'id="cook_minutes" min="0" value="70"' in html
    assert 'id="servings" min="1" value="4"' in html
    assert 'value="vegetarian, chilli"' in html
    assert "Imported from BBC Good Food" in html
    # The prefilled form must save to the normal create route, not back to import.
    assert 'action="/recipes/new"' in html


def test_import_from_saved_page(client, auth):
    auth.login()
    html = client.post("/recipes/new/import", content_type="multipart/form-data", data={
        "url": "",
        "page": (io.BytesIO(RECIPE_PAGE.encode()), "chilli.html"),
    }).get_data(as_text=True)
    assert 'value="Bean chilli"' in html


def test_import_rejects_non_html_upload(client, auth):
    auth.login()
    html = client.post("/recipes/new/import", content_type="multipart/form-data", data={
        "page": (io.BytesIO(b"hello"), "notes.txt"),
    }).get_data(as_text=True)
    assert "Choose a .html file" in html


def test_import_shows_site_errors(client, auth, monkeypatch):
    def blocked(url, public_only):
        raise BlockedError("www.waitrose.com refused the request. Open the page in your browser...")
    monkeypatch.setattr(recipes, "parse_recipe_page", blocked)
    auth.login()
    html = client.post("/recipes/new/import", data={
        "url": "https://www.waitrose.com/ecom/recipe/x"}).get_data(as_text=True)
    assert "refused the request" in html
    assert 'value="https://www.waitrose.com/ecom/recipe/x"' in html  # link kept for retry


@pytest.mark.parametrize("data, message", [
    ({"url": ""}, "Paste a recipe link"),
    ({"url": "not a link"}, "starting with https://"),
])
def test_import_bad_input(client, auth, data, message):
    auth.login()
    assert message in client.post("/recipes/new/import", data=data).get_data(as_text=True)


def test_import_refuses_private_addresses(client, auth):
    auth.login()
    html = client.post("/recipes/new/import", data={"url": "http://127.0.0.1:5000/"}).get_data(as_text=True)
    assert "not a public website" in html


def test_saving_imported_recipe(client, auth, app, fake_fetch):
    auth.login()
    client.post("/recipes/new/import", data={"url": "https://www.bbcgoodfood.com/recipes/chilli"})
    fields = recipes.imported_fields(build_recipe(RECIPE_PAGE, url="https://www.bbcgoodfood.com/recipes/chilli"))
    form = {k: "" if v is None else v for k, v in fields.items()}
    assert client.post("/recipes/new", data=form).status_code == 302
    with app.app_context():
        r = get_db().execute("SELECT * FROM recipes WHERE title = 'Bean chilli'").fetchone()
    assert (r["prep_minutes"], r["cook_minutes"], r["servings"]) == (15, 70, 4)
    assert r["tags"] == "vegetarian, chilli"
    assert "Source: BBC Good Food" in r["instructions"]


@pytest.mark.parametrize("text, minutes", [
    ("15 mins", 15), ("1 hr", 60), ("2 hrs 5 mins", 125), ("", None), ("about an hour", None),
])
def test_minutes(text, minutes):
    assert recipes._minutes(text) == minutes


@pytest.mark.parametrize("text, servings", [
    ("Serves 4", 4), ("Serves 4-6", 4), ("Makes 12 muffins", None), ("", None),
])
def test_servings(text, servings):
    assert recipes._servings(text) == servings
