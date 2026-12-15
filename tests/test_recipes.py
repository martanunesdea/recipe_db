import pytest

from recipe_db.db import get_db
from recipe_db.recipes import search_terms

RECIPE = {
    "title": "Leek risotto", "ingredients": "2 leeks\n300g rice", "instructions": "Stir\nStir more",
    "tags": "rice,  comfort ,", "prep_minutes": "10", "cook_minutes": "30", "servings": "4",
    "diet": "Vegetarian", "suggested_meal": "dinner", "season": "Winter",
}


def test_index_lists_only_own_recipes(client, auth):
    auth.login()
    response = client.get("/recipes/")
    assert b"Carrot soup" in response.data
    assert b"secret stew" not in response.data


@pytest.mark.parametrize("query, expected, unexpected", [
    ("carrots", b"Carrot soup", b"Tomato pasta"),       # plural finds singular
    ("tomatoes", b"Tomato pasta", b"Carrot soup"),
    ("onion carrot", b"Carrot soup", b"Tomato pasta"),  # every word must match
    ("soup", b"Carrot soup", b"Tomato pasta"),           # tags/title
    ("autumn", b"Carrot soup", b"Tomato pasta"),         # season
])
def test_search(client, auth, query, expected, unexpected):
    auth.login()
    response = client.get("/recipes/", query_string={"q": query})
    assert expected in response.data
    assert unexpected not in response.data


def test_search_never_returns_other_users_recipes(client, auth):
    auth.login()
    assert b"secret stew" not in client.get("/recipes/?q=stew").data


def test_search_terms():
    assert search_terms("Carrots  potatoes glass") == ["carrot", "potato", "glass"]


def test_create_recipe_with_metadata(client, auth, app):
    auth.login()
    response = client.post("/recipes/new", data=RECIPE)
    assert response.status_code == 302
    with app.app_context():
        r = get_db().execute("SELECT * FROM recipes WHERE title = 'Leek risotto'").fetchone()
    assert r["user_id"] == 1
    assert (r["prep_minutes"], r["cook_minutes"], r["servings"]) == (10, 30, 4)
    assert r["diet"] == "vegetarian" and r["season"] == "winter" and r["suggested_meal"] == "dinner"
    assert r["tags"] == "rice, comfort"
    page = client.get(response.headers["Location"]).data
    assert b"Leek risotto" in page and b"Prep 10 min" in page


def test_create_requires_fields(client, auth):
    auth.login()
    response = client.post("/recipes/new", data={**RECIPE, "title": "", "servings": "lots"})
    assert b"Title is required" in response.data
    assert b"whole number" in response.data


def test_edit_recipe(client, auth, app):
    auth.login()
    client.post("/recipes/1/edit", data={**RECIPE, "title": "Better carrot soup"})
    with app.app_context():
        assert get_db().execute("SELECT title FROM recipes WHERE id = 1").fetchone()[0] == "Better carrot soup"


@pytest.mark.parametrize("path, method", [
    ("/recipes/3", "get"), ("/recipes/3/edit", "get"), ("/recipes/3/edit", "post"), ("/recipes/3/delete", "post"),
])
def test_cannot_touch_other_users_recipe(client, auth, path, method):
    auth.login()
    response = getattr(client, method)(path, data=RECIPE)
    assert response.status_code == 404


def test_delete_keeps_calendar_history(client, auth, app):
    auth.login()
    client.post("/meals/new", data={"date": "2026-01-05", "meal_type": "dinner", "title": "Carrot soup", "makes_for": "2"})
    client.post("/recipes/1/delete")
    with app.app_context():
        db = get_db()
        assert db.execute("SELECT * FROM recipes WHERE id = 1").fetchone() is None
        meal = db.execute("SELECT * FROM meals").fetchone()
    assert meal["recipe_id"] is None
    assert meal["title"] == "Carrot soup"
