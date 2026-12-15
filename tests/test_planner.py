from datetime import date, timedelta

from recipe_db.db import get_db
from recipe_db.planner import week_start_for

TODAY = date.today()


def add_meal(client, **overrides):
    data = {"date": TODAY.isoformat(), "meal_type": "dinner", "title": "Carrot soup", "makes_for": "2"}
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
    add_meal(client, date=(TODAY - timedelta(days=7)).isoformat(), title="Tomato pasta", meal_type="lunch")
    page = client.get("/").data.decode()
    assert "Last week" in page and "This week" in page and "Next week" in page
    assert "Carrot soup" in page and "Tomato pasta" in page
    assert page.count('class="day-head"') == 21


def test_partial_slot_shows_how_many_more_to_plan(client, auth):
    auth.login()
    add_meal(client, makes_for="1")
    assert "1 more to plan" in client.get("/").data.decode()
    add_meal(client, title="Packed lunch", makes_for="1")
    assert "more to plan" not in client.get("/").data.decode()


def test_title_links_to_recipe_when_it_matches(client, auth, app):
    auth.login()
    add_meal(client, title="  carrot   SOUP ")  # case and spacing don't matter
    row = meals(app)[0]
    assert (row["recipe_id"], row["title"]) == (1, "Carrot soup")


def test_free_text_meal_without_recipe(client, auth, app):
    auth.login()
    add_meal(client, title="Carrot traybake")
    add_meal(client, title="Eating out")
    add_meal(client, title="Bob's secret stew")  # another user's recipe: just text for Alice
    rows = meals(app)
    assert [(r["title"], r["recipe_id"]) for r in rows] == [
        ("Carrot traybake", None), ("Eating out", None), ("Bob's secret stew", None)]
    page = client.get("/").data.decode()
    assert "Carrot traybake" in page and "Eating out" in page


def test_duplicates_in_a_slot(client, auth, app):
    auth.login()
    add_meal(client, makes_for="1")
    add_meal(client, makes_for="1")
    assert len(meals(app)) == 2


def test_meal_validation(client, auth, app):
    auth.login()
    assert "Give the meal a title" in add_meal(client, title="   ").data.decode()
    assert "Choose a date" in add_meal(client, date="not-a-date").data.decode()
    assert "between 1 and 20" in add_meal(client, makes_for="0").data.decode()
    assert meals(app) == []


YESTERDAY = (TODAY - timedelta(days=1)).isoformat()


def leftover_choices(client, **query):
    page = client.get("/meals/new", query_string=query).data.decode()
    select = page[page.index('id="meal-leftover"'):]
    return select[:select.index("</select>")]


def test_leftovers_link(client, auth, app):
    auth.login()
    add_meal(client, date=YESTERDAY, makes_for="4")
    add_meal(client, meal_type="lunch", title="Leftovers", leftover_of="1")
    assert meals(app)[1]["leftover_of"] == 1
    assert "from Carrot soup" in client.get("/").data.decode()
    assert "Leftovers must point" in add_meal(client, title="Leftovers", leftover_of="999").data.decode()


def test_leftovers_from_a_free_text_meal(client, auth, app):
    auth.login()
    add_meal(client, title="Carrot traybake", date=YESTERDAY, makes_for="3")
    add_meal(client, title="Work lunch", meal_type="lunch", makes_for="1", leftover_of="1")
    assert "from Carrot traybake" in client.get("/").data.decode()


def test_leftovers_must_come_from_an_earlier_meal(client, auth, app):
    auth.login()
    add_meal(client, makes_for="4")  # today's dinner
    tomorrow = (TODAY + timedelta(days=1)).isoformat()
    add_meal(client, title="Tomato pasta", date=tomorrow, makes_for="4")
    for kwargs in ({"meal_type": "lunch"}, {"meal_type": "dinner"}):  # same day: lunch is before dinner
        response = add_meal(client, title="Leftovers", leftover_of="1", makes_for="1", **kwargs)
        assert "earlier meal" in response.data.decode()
    response = add_meal(client, title="Leftovers", leftover_of="2", makes_for="1")
    assert "earlier meal" in response.data.decode()
    assert len(meals(app)) == 2
    # The picker for today's lunch doesn't offer today's dinner or tomorrow's meal.
    choices = leftover_choices(client, date=TODAY.isoformat(), meal_type="lunch")
    assert "Carrot soup" not in choices and "Tomato pasta" not in choices
    # Tomorrow's lunch can use today's dinner.
    assert "Carrot soup (2 spare)" in leftover_choices(client, date=tomorrow, meal_type="lunch")


def test_meal_eaten_by_whole_household_has_no_leftovers(client, auth, app):
    auth.login()
    add_meal(client, date=YESTERDAY, makes_for="2")  # household of 2 eats it all
    assert "Carrot soup" not in leftover_choices(client)
    response = add_meal(client, title="Leftovers", leftover_of="1", makes_for="1")
    assert "doesn&#39;t leave any spare portions" in response.data.decode()
    assert len(meals(app)) == 1


def test_spare_portions_account_for_slot_and_claims(client, auth, app):
    auth.login()
    # Household of 2: one has curry made for 4, the other has cheese on toast -> 3 spare.
    add_meal(client, title="Tomato pasta", date=YESTERDAY, makes_for="4")
    add_meal(client, title="Cheese on toast", date=YESTERDAY, makes_for="1")
    assert "Tomato pasta (3 spare)" in leftover_choices(client)
    assert "Cheese on toast" not in leftover_choices(client)
    add_meal(client, title="Leftovers", meal_type="lunch", leftover_of="1", makes_for="2")
    assert "Tomato pasta (1 spare)" in leftover_choices(client)
    response = add_meal(client, title="Leftovers", leftover_of="1", makes_for="2")
    assert "only has 1 spare portion." in response.data.decode()
    add_meal(client, title="Leftovers", leftover_of="1", makes_for="1")
    assert "Tomato pasta" not in leftover_choices(client)
    # Editing a leftovers entry still offers its own source.
    assert "Tomato pasta (2 spare)" in client.get("/meals/3/edit").data.decode()


def test_skipped_meal_has_no_leftovers(client, auth):
    auth.login()
    add_meal(client, date=YESTERDAY, makes_for="4")
    client.post("/meals/1/toggle-cooked")
    assert "Carrot soup" not in leftover_choices(client)


def test_edit_skip_and_delete_meal(client, auth, app):
    auth.login()
    add_meal(client)
    client.post("/meals/1/edit", data={"date": TODAY.isoformat(), "meal_type": "lunch", "title": "Tomato pasta",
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


def test_prefill_from_recipe_page(client, auth):
    auth.login()
    page = client.get("/meals/new?recipe_id=2").data.decode()
    assert 'value="Tomato pasta"' in page
    assert 'value="Bob' not in client.get("/meals/new?recipe_id=3").data.decode()  # not Alice's


def test_renamed_recipe_updates_calendar(client, auth):
    auth.login()
    add_meal(client)
    client.post("/recipes/1/edit", data={"title": "Spiced carrot soup", "ingredients": "carrots",
                                         "instructions": "cook"})
    assert "Spiced carrot soup" in client.get("/").data.decode()


def test_leftover_options_skip_eating_out_and_list_recent_first(client, auth):
    auth.login()
    add_meal(client, title="Eating out", date=(TODAY - timedelta(days=1)).isoformat(), makes_for="4")
    add_meal(client, title="Carrot traybake", date=(TODAY - timedelta(days=3)).isoformat(), makes_for="4")
    add_meal(client, title="Tomato pasta", date=(TODAY - timedelta(days=2)).isoformat(), makes_for="4")
    choices = leftover_choices(client)
    assert "Eating out" not in choices
    assert choices.index("Tomato pasta") < choices.index("Carrot traybake")
