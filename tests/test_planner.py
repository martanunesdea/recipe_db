from datetime import date, timedelta

from recipe_db.db import get_db
from recipe_db.planner import week_start_for

TODAY = date.today()


def add_meal(client, **overrides):
    data = {"date": TODAY.isoformat(), "meal_type": "dinner", "recipe_id": "1", "makes_for": "2"}
    data.update(overrides)
    return client.post("/meals/new", data=data)


def meals(app):
    with app.app_context():
        return get_db().execute("SELECT * FROM meals ORDER BY id").fetchall()


def test_week_start_for():
    wednesday = date(2026, 12, 16)
    assert week_start_for(wednesday, "monday") == date(2026, 12, 14)
    assert week_start_for(wednesday, "sunday") == date(2026, 12, 13)
    assert week_start_for(date(2026, 12, 13), "sunday") == date(2026, 12, 13)


def test_calendar_shows_three_weeks_and_meals(client, auth):
    auth.login()
    add_meal(client)
    add_meal(client, date=(TODAY - timedelta(days=7)).isoformat(), recipe_id="2", meal_type="lunch")
    page = client.get("/").data.decode()
    assert "Last week" in page and "This week" in page and "Next week" in page
    assert "Carrot soup" in page and "Tomato pasta" in page
    assert page.count('class="day-head"') == 21


def test_partial_slot_shows_how_many_more_to_plan(client, auth):
    auth.login()
    add_meal(client, makes_for="1")
    assert "1 more to plan" in client.get("/").data.decode()
    add_meal(client, recipe_id="", label="Packed lunch", makes_for="1")
    assert "more to plan" not in client.get("/").data.decode()


def test_label_only_meal_and_duplicates_in_a_slot(client, auth, app):
    auth.login()
    add_meal(client, recipe_id="", label="Eating out")
    add_meal(client)
    add_meal(client)
    rows = meals(app)
    assert len(rows) == 3
    assert rows[0]["recipe_id"] is None and rows[0]["label"] == "Eating out"


def test_meal_validation(client, auth, app):
    auth.login()
    assert "recipe or give the meal a label" in add_meal(client, recipe_id="", label="").data.decode()
    assert "Choose a date" in add_meal(client, date="not-a-date").data.decode()
    assert "between 1 and 20" in add_meal(client, makes_for="0").data.decode()
    assert "in your collection" in add_meal(client, recipe_id="3").data.decode()  # Bob's recipe
    assert meals(app) == []


def test_leftovers_link(client, auth, app):
    auth.login()
    add_meal(client)
    add_meal(client, date=(TODAY + timedelta(days=1)).isoformat(), meal_type="lunch",
             recipe_id="1", label="Leftovers", leftover_of="1")
    assert meals(app)[1]["leftover_of"] == 1
    assert "Leftovers" in add_meal(client, leftover_of="999").data.decode()


def test_edit_skip_and_delete_meal(client, auth, app):
    auth.login()
    add_meal(client)
    client.post("/meals/1/edit", data={"date": TODAY.isoformat(), "meal_type": "lunch", "recipe_id": "2",
                                       "makes_for": "2", "skipped": "1"})
    row = meals(app)[0]
    assert (row["meal_type"], row["recipe_id"], row["cooked"]) == ("lunch", 2, 0)
    client.post("/meals/1/toggle-cooked")
    assert meals(app)[0]["cooked"] == 1
    client.post("/meals/1/delete")
    assert meals(app) == []


def test_meals_are_private(client, auth, app):
    auth.login()
    add_meal(client)
    auth.logout()
    auth.login("bob")
    assert "Carrot soup" not in client.get("/").data.decode()
    assert client.get("/meals/1/edit").status_code == 404
    assert client.post("/meals/1/delete").status_code == 404
    assert len(meals(app)) == 1


def test_redirect_after_add_stays_on_site(client, auth):
    auth.login()
    assert add_meal(client, next="https://evil.example").headers["Location"].startswith("/?week=")
    assert add_meal(client, next="/recipes/").headers["Location"] == "/recipes/"


def test_suggestions_empty_state_then_populated(client, auth, app):
    auth.login()
    assert "Add recipes and meals from last week to see suggestions" in client.get("/").data.decode()
    add_meal(client, date=(TODAY - timedelta(days=60)).isoformat())
    page = client.get("/").data.decode()
    assert "Not had for a while" in page
    assert "Last eaten 8 weeks ago" in page
