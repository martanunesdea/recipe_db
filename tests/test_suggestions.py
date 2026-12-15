from datetime import date, timedelta

from recipe_db.suggestions import build_suggestions, in_season, season_of

TODAY = date(2026, 12, 15)
RECIPES = [
    {"id": 1, "title": "Soup", "season": "winter"},
    {"id": 2, "title": "Salad", "season": "summer"},
    {"id": 3, "title": "Curry", "season": ""},
    {"id": 4, "title": "Mince pies", "season": "christmas"},
    {"id": 5, "title": "Pasta", "season": ""},
]


def ago(days):
    return TODAY - timedelta(days=days)


def titles(items):
    return [s.recipe["title"] for s in items]


def test_no_history_means_no_suggestions():
    result = build_suggestions(RECIPES, [], [], TODAY)
    assert not result.has_history


def test_future_meals_are_not_history():
    result = build_suggestions(RECIPES, [(1, TODAY + timedelta(days=1))], [], TODAY)
    assert not result.has_history


def test_recently_eaten_and_planned_are_excluded():
    eaten = [(1, ago(3)), (2, ago(100)), (3, ago(100))]
    result = build_suggestions(RECIPES, eaten, planned_ids=[3], today=TODAY)
    everything = [t for group in result.groups.values() for t in titles(group)]
    assert "Soup" not in everything   # eaten 3 days ago
    assert "Curry" not in everything  # already planned
    assert "Salad" in titles(result.groups["Not had for a while"])


def test_stale_threshold_and_ordering():
    eaten = [(3, ago(43)), (5, ago(90)), (1, ago(30))]
    result = build_suggestions(RECIPES, eaten, [], TODAY, stale_days=42)
    # Pasta (90 days) before Curry (43 days); Soup (30 days) is not stale yet.
    assert titles(result.groups["Not had for a while"]) == ["Pasta", "Curry"]


def test_seasonal_recipes_come_first():
    eaten = [(1, ago(50)), (5, ago(200))]
    result = build_suggestions(RECIPES, eaten, [], TODAY)
    assert titles(result.groups["Not had for a while"]) == ["Soup", "Pasta"]
    assert result.groups["Not had for a while"][0].seasonal


def test_this_time_last_year():
    eaten = [(3, ago(365 - 10)), (5, ago(365 + 40)), (2, ago(365 + 2))]
    result = build_suggestions(RECIPES, eaten, [], TODAY, last_year_window=21)
    assert titles(result.groups["This time last year"]) == ["Salad", "Curry"]  # closest date first
    assert "Pasta" in titles(result.groups["Not had for a while"])            # outside the window


def test_untried_recipes_and_limit():
    result = build_suggestions(RECIPES, [(3, ago(1))], [], TODAY, limit=2)
    # Mince pies and Soup are in season so they lead.
    assert titles(result.groups["Not tried yet"]) == ["Mince pies", "Soup"]


def test_seasons():
    assert season_of(date(2026, 1, 1)) == "winter"
    assert season_of(date(2026, 7, 1)) == "summer"
    assert season_of(date(2026, 10, 1)) == "autumn"
    assert in_season("Summer, autumn", date(2026, 9, 1))
    assert in_season("december", TODAY)
    assert in_season("Dec", TODAY)
    assert not in_season("summer", TODAY)
    assert not in_season("", TODAY)
