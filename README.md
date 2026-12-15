# Meal Planner (recipe_db)

A small web app for planning meals from your own recipe collection.

- **Recipe collection**: private to each account. Search by ingredient, title, tags, diet or
  season ("carrots" also finds "carrot"). Recipes can record prep/cook time, servings, diet,
  whether they suit lunch or dinner, and the time of year they suit best.
- **Calendar**: last week, this week and next week. Each day has lunch and dinner. A slot can
  hold several entries (e.g. one person has cheese on toast while the other has leftovers). Each
  entry is a recipe and/or a label ("Eating out", "Packed lunch") and says how many people it
  feeds. Slots that feed fewer people than the household size show how many are still to plan.
  Entries can point back to the meal they are leftovers from. Planned meals count as eaten unless
  marked as "didn't happen".
- **Suggestions**: what you ate around this time last year, what you haven't had for a while,
  and recipes not yet on the calendar. Recipes in season come first, and anything eaten
  recently or already planned is left out. The thresholds are in `recipe_db/config.py`
  (`SUGGEST_*`).
- **Settings**: household size, week start day (Monday/Sunday), measurement units (stored, not
  yet applied), password.

One account can be shared by a household.

## Stack

Flask, SQLite and server-rendered Jinja templates, with a little vanilla JS for the quick-add
dialog. Forms are CSRF-protected with Flask-WTF.

## Project structure

```
recipe_db/
  __init__.py      app factory
  config.py        default settings (overridable with FLASK_* environment variables)
  db.py            SQLite connection + CLI commands (init-db, import-recipes)
  schema.sql       users, recipes, meals
  auth.py          register / login / logout, login_required
  recipes.py       recipe collection: list, search, add, edit, delete
  planner.py       landing page, 3-week calendar, add/edit/remove meals
  suggestions.py   suggestion logic (pure Python, no Flask)
  settings.py      account settings
  seed/recipes.json  the original 25 recipes, cleaned up
  templates/, static/
tests/             pytest suite
recipes/           older scripts for parsing recipe text files
```

## Running locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e . pytest
flask --app recipe_db init-db           # creates instance/recipe_db.sqlite
flask --app recipe_db run --debug
```

Register in the browser, then load the bundled recipes into your account:

```bash
flask --app recipe_db import-recipes <your-username>
```

Run the tests with `pytest`.

## Configuration / hosting

Settings are read from environment variables prefixed `FLASK_`:

| Variable | Purpose |
|---|---|
| `FLASK_SECRET_KEY` | **Required when hosted.** A long random string, e.g. `python -c "import secrets; print(secrets.token_hex(32))"` |
| `FLASK_DATABASE` | Path to the SQLite file (default `instance/recipe_db.sqlite`) |
| `FLASK_SESSION_COOKIE_SECURE` | Set to `true` when served over HTTPS |
| `FLASK_SUGGEST_RECENT_DAYS`, ... | Override any suggestion threshold |

A production server can run the app with, for example, `gunicorn 'recipe_db:create_app()'`.
