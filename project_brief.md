# Meal Planner: project brief

## Goal

Make it easy for a household to decide what to eat. The app keeps the household's own recipe
collection and a calendar of past and planned meals. It uses that history to suggest what to
cook next, such as something not eaten for a while or something eaten this time last year.

## Intended user and use cases

**User:** a household of one or more people sharing a single login, such as a couple. The
first user is the author, for personal use.

**Use cases**
- Keep a private collection of favourite recipes and find one by ingredient ("what can I do
  with carrots?").
- Save a recipe found online by pasting its link.
- Plan lunches and dinners for the coming week, and record what was actually eaten.
- Plan leftovers: cook extra once, then eat it at a later meal.
- Record meals that aren't recipes, such as "Eating out", "Work lunch" or "Takeaway".
- Get ideas when stuck: forgotten favourites, seasonal dishes, and what was eaten this time
  last year.

## Features

### 1. Recipe collection

A private list of the household's recipes. Visitors who haven't logged in can't see it.

- **Recipe contents:**
  - title, ingredients (one per line) and instructions (one step per line);
  - optional metadata: prep and cook time, servings, diet (e.g. vegetarian, vegan), tags, a
    **suggested meal** (any, lunch or dinner) and a **season** (free text such as "autumn,
    winter" or "December").
- **Adding recipes:** there are three ways.
  1. Type it into the Add recipe form.
  2. **Import from a link.** Paste a recipe URL and the form is pre-filled for review before
     saving. This works on most recipe sites (BBC Good Food, Jamie Oliver…), because it reads
     the standard schema.org recipe data those sites publish. US measures and words are
     converted to UK/metric.
  3. **Import from a saved web page.** For sites that block automated fetching (e.g. Waitrose),
     save the page in the browser and upload the `.html` file.
- **Browse and search:**
  - Search covers title, ingredients, instructions, tags, diet and season.
  - Every word must match, and plurals are loosely handled, so "carrots" finds "carrot".
  - Popular tags are offered as quick filters.
- **Recipe page:**
  - Shows the full recipe, its metadata and its history (when it was last eaten and when it
    is next planned).
  - From here you can edit or delete the recipe, or plan it.
  - Deleting a recipe keeps past calendar entries, which still show their title.

### 2. Calendar

A three-week view (last week, this week and next week) with lunch and dinner for each day,
plus Earlier/Later navigation.

- **Adding a meal:**
  - Click an empty slot or "+" to open a quick-add dialog. A full-page form is also available.
  - Each meal has one **Title** field that autocompletes from the recipe collection but
    accepts any text, so "Carrot traybake" works even if it isn't a saved recipe.
  - Quick options are offered: Leftovers, Eating out, Packed lunch, Work lunch and Takeaway.
  - When the title matches a recipe, the meal links to it.
- **Several entries per slot:** e.g. one person has cheese on toast while the other has
  leftovers.
  - Each entry says how many people it **makes for**. This defaults to the household size.
  - A slot that feeds fewer people than the household shows "N more to plan".
- **Leftovers:**
  - Cooking for more people than the household creates spare portions.
  - A "Leftovers" meal can name which earlier meal it comes from.
  - The source must be **an earlier meal**, from within the last 7 days, that **has spare
    portions left** once that slot's eaters and any other leftovers are taken into account.
  - Meals that are skipped, eaten out, packed lunches or themselves leftovers are not offered.
- **Cooked or skipped:**
  - Planned meals count as eaten by default.
  - A meal can be marked "didn't happen", which removes it from history and leftovers.

### 3. Suggestions

Shown below the calendar, grouped as:

- **This time last year:** recipes eaten within ±21 days of today's date last year.
- **Not had for a while:** recipes last eaten more than 42 days ago.
- **Not tried yet:** recipes in the collection that have never been eaten.

How the groups are built:
- Recipes eaten in the last 14 days or already planned are left out.
- Recipes whose **season** matches the current time of year come first.
- Each suggestion has a "Plan" button that opens the quick-add dialog.
- With no history, the area shows "Add recipes and meals from last week to see suggestions".
- All the thresholds are settings (`SUGGEST_*`), not hard-coded.

### 4. Settings

- Household size (1–20).
- Week starts on Monday or Sunday.
- Measurement units, metric or imperial. These are stored but not yet applied.
- Change password.

## UI layout

- **Top bar:** "Meal Planner" brand, then Calendar · Recipes · Settings · Log out. A logged-out
  visitor sees a landing page with Log in / Register.
- **Calendar (home page):** a week heading and a grid of days. Each day has a lunch row and a
  dinner row holding meal cards (title, "for N", leftovers source, skipped state) and a "+".
  Suggestion groups sit underneath.
- **Recipes:** a search box and tag chips above a list of recipe cards. The recipe page has
  the details and actions. The Add recipe page has an "Import from a web page" card above the
  form.
- **Styling:** a single stylesheet, server-rendered pages and a narrow content column for
  forms. The layout works on mobile. Success and error messages appear as banners at the top.

## Technical specs

- **Stack:** Python 3.9+, Flask 3, Jinja templates, SQLite. There is no front-end framework,
  only a small vanilla-JS file for the quick-add dialog, title autocomplete and leftover
  filtering. Without JS, the pages still work through plain forms and a `<datalist>`.
- **Structure:** an app factory with blueprints: `auth`, `recipes`, `planner`, `settings`.
  - The suggestion logic is pure Python in `suggestions.py`.
  - `recipe_scraper/` is a standalone, standard-library-only package with its own CLI
    (`python -m recipe_scraper URL`).
- **Data model:**
  - `users`: login, household size, units, week start.
  - `recipes`: owned by a user.
  - `meals`: date, lunch/dinner, title, optional recipe link, makes_for, cooked flag and an
    optional `leftover_of` pointing to another meal.
  - The schema version is tracked with `PRAGMA user_version`, and migrations run on start-up.
- **Authentication:**
  - Register with username, email and password (at least 8 characters). Log in with username
    or email.
  - Passwords are hashed with pbkdf2-sha256.
  - Sessions use cookies, and logout is POST-only.
  - Every query is scoped to the logged-in user, and other users' items return 404.
- **Security:**
  - CSRF protection on every form (Flask-WTF).
  - Redirects after saving only go to same-site paths.
  - URL import refuses private/local network addresses, including through redirects.
  - Uploaded pages are limited to 10 MB.
- **Configuration:** settings can be overridden with `FLASK_*` environment variables
  (`FLASK_SECRET_KEY`, `FLASK_DATABASE`, `FLASK_SESSION_COOKIE_SECURE`, suggestion
  thresholds).
- **Data tooling:** the CLI has `init-db` and `import-recipes USERNAME`. The latter loads the 25
  cleaned seed recipes from `recipe_db/seed/recipes.json`.
- **Tests:** a pytest suite of 111 tests covering auth, recipes, planner, leftovers,
  suggestions, settings, migrations and the scraper. It runs in about 2 seconds.
- **Hosting:** not yet deployed. Intended to run under a WSGI server, e.g.
  `gunicorn 'recipe_db:create_app()'`.

## Known weaknesses and open work

**Features not finished**
- **Units setting does nothing yet.** Ingredients are free text, so converting between metric
  and imperial needs structured ingredients (quantity, unit, item). That work was deferred.
- **Imported recipes leave some fields blank.** Diet, season and suggested meal must be set by
  hand. The source link is appended to the instructions because there is no source/URL field.
- **No history import.** A separate tool is planned for loading past meals, so that
  suggestions work from day one.

**Behaviour to be aware of**
- **Free-text meals don't feed suggestions.** Only meals linked to a saved recipe count as
  "eaten", so a dish cooked often under a free-text title is never suggested.
- **The leftovers model is a heuristic.** Within a slot, the smallest meals are assumed to feed
  people first. Leftover meals saved before the spare-portion rules existed may now fail
  validation when edited.
- **Seasons assume the northern hemisphere** and are matched loosely by keyword ("autumn",
  "Dec", "christmas"…).
- **"Today" is the server's date.** Once hosted, the calendar and suggestions follow the
  server's time zone, not the user's.

**URL import limits**
- Pages that build the recipe with JavaScript, and sites behind bot checks (Cloudflare,
  Waitrose), can't be fetched. The saved-page upload is the workaround.
- The fetch happens during the web request, with a timeout of up to 20 seconds, which ties up
  a worker.

**Accounts and hosting**
- No password reset or email verification. The email address is collected but unused.
- No login rate limiting.
- SQLite with a single file is fine for a household, but backups and the hosting setup still
  need deciding. `FLASK_SECRET_KEY` must be set when hosted.

**Housekeeping**
- `README.md` still describes the old meal "label" field.
- `recipe_scraper/README.md` refers to the old app (`recipe_add()`, "press Submit").
- Old root-level scripts (`ml_test.py`, `parse_*.py`, `recipes/`) predate the planner and could
  be archived or removed.
