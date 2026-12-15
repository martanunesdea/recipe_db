"""Landing page, the 3-week meal calendar, and adding/editing calendar entries."""
from datetime import date, timedelta

from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template, request,
                   url_for)

from .auth import login_required
from .db import get_db
from .recipes import list_recipes
from .suggestions import build_suggestions

bp = Blueprint("planner", __name__)

MEAL_TYPES = ("lunch", "dinner")
# Offered by the title autocomplete alongside the user's recipes.
QUICK_TITLES = ("Leftovers", "Eating out", "Packed lunch", "Work lunch", "Takeaway")
MAX_TITLE = 120


# ---------- helpers ----------

def parse_date(value, default=None):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return default


def week_start_for(day, week_start):
    first = 0 if week_start == "monday" else 6  # date.weekday(): Monday = 0, Sunday = 6
    return day - timedelta(days=(day.weekday() - first) % 7)


def get_meal(meal_id):
    meal = get_db().execute(
        "SELECT * FROM meals WHERE id = ? AND user_id = ?", (meal_id, g.user["id"])
    ).fetchone()
    if meal is None:
        abort(404)
    return meal


def meals_between(user_id, start, end):
    return get_db().execute(
        "SELECT m.*, r.title AS recipe_title,"
        "  COALESCE(sr.title, s.title) AS leftover_title, s.date AS leftover_date"
        " FROM meals m"
        " LEFT JOIN recipes r ON r.id = m.recipe_id"
        " LEFT JOIN meals s ON s.id = m.leftover_of"
        " LEFT JOIN recipes sr ON sr.id = s.recipe_id"
        " WHERE m.user_id = ? AND m.date BETWEEN ? AND ?"
        " ORDER BY m.date, m.meal_type, m.id",
        (user_id, start.isoformat(), end.isoformat()),
    ).fetchall()


def meal_name(meal):
    # A linked recipe's current title wins, so renaming a recipe updates the calendar.
    return meal["recipe_title"] or meal["title"]


def is_leftovers(title):
    return "leftover" in (title or "").lower()


# How far back the leftovers picker looks.
LEFTOVER_DAYS = 7

# Meals that can't leave leftovers to point back to.
NOT_LEFTOVER_SOURCES = {"eating out", "packed lunch", "work lunch"}


def slot_key(day, meal_type):
    """Orders meals in time: lunch comes before dinner on the same day."""
    return (str(day), MEAL_TYPES.index(meal_type))


def leftover_sources(user, start, end, before=None, exclude_meal_id=None):
    """Meals in [start, end] that still have spare portions, most recent first.

    A meal has spare portions when it makes for more people than eat it. The household is
    shared out across the entries in a slot, smallest first (so with curry for 4 and cheese on
    toast for 1, one person has each and the curry has 3 spare). Portions already claimed by
    other leftovers entries are subtracted. `before` = (date, meal_type)
    keeps only meals that come before that slot; `exclude_meal_id` is the leftovers entry being
    edited, so its own claim doesn't count.
    """
    rows = meals_between(user["id"], start, end)
    by_slot = {}
    for m in rows:
        by_slot.setdefault((m["date"], m["meal_type"]), []).append(m)
    eaters = {}
    for entries in by_slot.values():
        people = user["household_size"]
        for m in sorted(entries, key=lambda e: (e["makes_for"], e["id"])):
            eaters[m["id"]] = min(m["makes_for"], people)
            people -= eaters[m["id"]]
    claimed = {
        row["leftover_of"]: row["portions"]
        for row in get_db().execute(
            "SELECT leftover_of, SUM(makes_for) AS portions FROM meals"
            " WHERE user_id = ? AND leftover_of IS NOT NULL AND id != ? GROUP BY leftover_of",
            (user["id"], exclude_meal_id or 0),
        )
    }
    limit = slot_key(*before) if before else None
    sources = []
    for m in rows:
        name = meal_name(m)
        if (m["leftover_of"] or not m["cooked"] or m["id"] == exclude_meal_id or is_leftovers(name)
                or name.strip().lower() in NOT_LEFTOVER_SOURCES):
            continue
        if limit and slot_key(m["date"], m["meal_type"]) >= limit:
            continue
        spare = m["makes_for"] - eaters[m["id"]] - claimed.get(m["id"], 0)
        if spare > 0:
            source = dict(m)
            source["spare"] = spare
            sources.append(source)
    return sorted(sources, key=lambda m: slot_key(m["date"], m["meal_type"]), reverse=True)


def find_recipe_by_title(user_id, title, preferred_id=None):
    """The user's recipe whose title matches (ignoring case), or None for a free-text meal."""
    rows = get_db().execute(
        "SELECT id, title FROM recipes WHERE user_id = ? AND lower(trim(title)) = lower(?)",
        (user_id, title.strip()),
    ).fetchall()
    for row in rows:
        if row["id"] == preferred_id:
            return row
    return rows[0] if rows else None


def build_weeks(user, anchor):
    """Three weeks (previous, current, next) around the anchor date, grouped by day and meal."""
    today = date.today()
    first = week_start_for(anchor, user["week_start"]) - timedelta(days=7)
    last = first + timedelta(days=20)
    by_slot = {}
    for m in meals_between(user["id"], first, last):
        by_slot.setdefault((m["date"], m["meal_type"]), []).append(m)

    this_week = week_start_for(today, user["week_start"])
    weeks = []
    for w in range(3):
        start = first + timedelta(days=7 * w)
        offset = (start - this_week).days // 7
        name = {-1: "Last week", 0: "This week", 1: "Next week"}.get(
            offset, f"Week of {start.day} {start:%b}"
        )
        days = []
        for d in range(7):
            day = start + timedelta(days=d)
            slots = {}
            for meal_type in MEAL_TYPES:
                entries = by_slot.get((day.isoformat(), meal_type), [])
                covered = sum(e["makes_for"] for e in entries)
                slots[meal_type] = {
                    "entries": entries,
                    "covered": covered,
                    "missing": max(user["household_size"] - covered, 0),
                }
            days.append({"date": day, "is_today": day == today, "is_past": day < today, "slots": slots})
        weeks.append({"name": name, "start": start, "end": start + timedelta(days=6), "days": days})
    return weeks, first, last


def get_suggestions(user):
    cfg = current_app.config
    today = date.today()
    db = get_db()
    eaten = [
        (row["recipe_id"], date.fromisoformat(row["date"]))
        for row in db.execute(
            "SELECT recipe_id, date FROM meals WHERE user_id = ? AND cooked = 1"
            " AND recipe_id IS NOT NULL AND date <= ?",
            (user["id"], today.isoformat()),
        )
    ]
    planned = [
        row["recipe_id"]
        for row in db.execute(
            "SELECT DISTINCT recipe_id FROM meals WHERE user_id = ? AND recipe_id IS NOT NULL AND date > ?",
            (user["id"], today.isoformat()),
        )
    ]
    recipes = [dict(r) for r in list_recipes(user["id"])]
    return build_suggestions(
        recipes, eaten, planned, today,
        recent_days=cfg["SUGGEST_RECENT_DAYS"],
        stale_days=cfg["SUGGEST_STALE_DAYS"],
        last_year_window=cfg["SUGGEST_LAST_YEAR_WINDOW_DAYS"],
        limit=cfg["SUGGEST_LIMIT"],
    )


def parse_meal_form(form, user, meal_id=None):
    errors = []
    day = parse_date(form.get("date"))
    if day is None:
        errors.append("Choose a date.")
    meal_type = form.get("meal_type")
    if meal_type not in MEAL_TYPES:
        errors.append("Choose lunch or dinner.")
        meal_type = "dinner"

    # One title field: if it names one of the user's recipes the meal is linked to it,
    # otherwise it's a free-text meal ("Carrot traybake", "Eating out", "Leftovers").
    title = " ".join(form.get("title", "").split())[:MAX_TITLE]
    recipe_id = None
    if not title:
        errors.append("Give the meal a title, e.g. a recipe name, “Eating out” or “Leftovers”.")
    else:
        # recipe_id comes from the autocomplete; it only breaks ties between same-named recipes.
        recipe = find_recipe_by_title(user["id"], title, form.get("recipe_id", type=int))
        if recipe is not None:
            recipe_id, title = recipe["id"], recipe["title"]

    try:
        makes_for = int(form.get("makes_for") or user["household_size"])
    except ValueError:
        makes_for = 0
    if not 1 <= makes_for <= 20:
        errors.append("“Makes for” must be between 1 and 20 people.")
        makes_for = user["household_size"]

    leftover_of = form.get("leftover_of") or None
    if leftover_of is not None:
        try:
            leftover_of = int(leftover_of)
        except ValueError:
            leftover_of = None
        source = get_db().execute(
            "SELECT * FROM meals WHERE id = ? AND user_id = ?", (leftover_of, user["id"])
        ).fetchone()
        if source is None or leftover_of == meal_id:
            errors.append("Leftovers must point to another meal on your calendar.")
            leftover_of = None
        elif day is not None:
            error = check_leftover_source(user, source, day, meal_type, makes_for, meal_id)
            if error:
                errors.append(error)
                leftover_of = None

    cooked = 0 if form.get("skipped") else 1
    data = dict(date=day.isoformat() if day else "", meal_type=meal_type, recipe_id=recipe_id,
                title=title, makes_for=makes_for, leftover_of=leftover_of, cooked=cooked)
    return data, errors


def check_leftover_source(user, source, day, meal_type, makes_for, meal_id):
    """Why `source` can't provide these leftovers, or None if it can."""
    name = source["title"]
    if slot_key(source["date"], source["meal_type"]) >= slot_key(day.isoformat(), meal_type):
        return f"Leftovers must come from an earlier meal than this one, not {name}."
    src_day = date.fromisoformat(source["date"])
    match = [s for s in leftover_sources(user, src_day, src_day, exclude_meal_id=meal_id)
             if s["id"] == source["id"]]
    if not match:
        return (f"{name} doesn't leave any spare portions: it makes for {source['makes_for']} "
                f"and is eaten at that meal.")
    if makes_for > match[0]["spare"]:
        spare = match[0]["spare"]
        return f"{name} only has {spare} spare portion{'s' if spare != 1 else ''}."
    return None


def safe_next(default):
    target = request.values.get("next", "")
    # Only allow redirects within this site.
    if target.startswith("/") and not target.startswith("//"):
        return target
    return default


def form_context(meal=None):
    anchor = parse_date(meal["date"], date.today()) if meal else date.today()
    before = (anchor.isoformat(), meal["meal_type"]) if meal and meal.get("meal_type") in MEAL_TYPES else None
    return dict(
        meal=meal,
        meal_types=MEAL_TYPES,
        leftover_options=leftover_sources(
            g.user, anchor - timedelta(days=LEFTOVER_DAYS), anchor, before=before,
            exclude_meal_id=meal.get("id") if meal else None,
        ),
        meal_name=meal_name,
        next_url=safe_next(url_for("index")),
        **title_options(g.user["id"]),
    )


def title_options(user_id):
    """Data for the title autocomplete."""
    return dict(
        autocomplete={
            "recipes": [{"id": r["id"], "title": r["title"]} for r in list_recipes(user_id)],
            "quick": list(QUICK_TITLES),
        },
        quick_titles=QUICK_TITLES,
    )


# ---------- views ----------

@bp.route("/")
def index():
    if g.user is None:
        return render_template("landing.html")
    anchor = parse_date(request.args.get("week"), date.today())
    weeks, first, last = build_weeks(g.user, anchor)
    return render_template(
        "planner/calendar.html",
        weeks=weeks,
        prev_week=(anchor - timedelta(days=7)).isoformat(),
        next_week=(anchor + timedelta(days=7)).isoformat(),
        showing_today=first <= date.today() <= last and request.args.get("week") is None,
        suggestions=get_suggestions(g.user),
        meal_types=MEAL_TYPES,
        # The dialog can target any day shown, so offer everything; JS narrows it to earlier meals.
        leftover_options=leftover_sources(g.user, first - timedelta(days=LEFTOVER_DAYS), last),
        meal_name=meal_name,
        today=date.today(),
        **title_options(g.user["id"]),
    )


@bp.route("/meals/new", methods=("GET", "POST"))
@login_required
def new_meal():
    if request.method == "POST":
        data, errors = parse_meal_form(request.form, g.user)
        if not errors:
            db = get_db()
            db.execute(
                "INSERT INTO meals (user_id, date, meal_type, recipe_id, title, makes_for, cooked, leftover_of)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (g.user["id"], data["date"], data["meal_type"], data["recipe_id"], data["title"],
                 data["makes_for"], data["cooked"], data["leftover_of"]),
            )
            db.commit()
            flash("Added to the calendar.", "success")
            return redirect(safe_next(url_for("index", week=data["date"])))
        for e in errors:
            flash(e, "error")
        return render_template("planner/meal_form.html", **form_context(data))

    # Pre-fill from the query string, e.g. /meals/new?recipe_id=3 from a recipe page.
    recipe_id = request.args.get("recipe_id", type=int)
    recipe = None
    if recipe_id is not None:
        recipe = get_db().execute(
            "SELECT id, title FROM recipes WHERE id = ? AND user_id = ?", (recipe_id, g.user["id"])
        ).fetchone()
    prefill = dict(
        date=request.args.get("date", date.today().isoformat()),
        meal_type=request.args.get("meal_type", "dinner"),
        recipe_id=recipe["id"] if recipe else None,
        title=recipe["title"] if recipe else request.args.get("title", ""),
        makes_for=request.args.get("makes_for", g.user["household_size"], type=int),
        leftover_of=None, cooked=1,
    )
    return render_template("planner/meal_form.html", **form_context(prefill))


@bp.route("/meals/<int:meal_id>/edit", methods=("GET", "POST"))
@login_required
def edit_meal(meal_id):
    meal = get_meal(meal_id)
    if request.method == "POST":
        data, errors = parse_meal_form(request.form, g.user, meal_id=meal_id)
        if not errors:
            db = get_db()
            db.execute(
                "UPDATE meals SET date = ?, meal_type = ?, recipe_id = ?, title = ?, makes_for = ?,"
                " cooked = ?, leftover_of = ? WHERE id = ? AND user_id = ?",
                (data["date"], data["meal_type"], data["recipe_id"], data["title"], data["makes_for"],
                 data["cooked"], data["leftover_of"], meal_id, g.user["id"]),
            )
            db.commit()
            flash("Meal updated.", "success")
            return redirect(safe_next(url_for("index", week=data["date"])))
        for e in errors:
            flash(e, "error")
        data["id"] = meal_id
        return render_template("planner/meal_form.html", **form_context(data))
    meal = dict(meal)
    recipe = get_db().execute("SELECT title FROM recipes WHERE id = ?", (meal["recipe_id"],)).fetchone()
    if recipe is not None:
        meal["title"] = recipe["title"]  # show the recipe's current name
    return render_template("planner/meal_form.html", **form_context(meal))


@bp.route("/meals/<int:meal_id>/delete", methods=("POST",))
@login_required
def delete_meal(meal_id):
    meal = get_meal(meal_id)
    db = get_db()
    db.execute("DELETE FROM meals WHERE id = ? AND user_id = ?", (meal_id, g.user["id"]))
    db.commit()
    flash("Removed from the calendar.", "success")
    return redirect(safe_next(url_for("index", week=meal["date"])))


@bp.route("/meals/<int:meal_id>/toggle-cooked", methods=("POST",))
@login_required
def toggle_cooked(meal_id):
    meal = get_meal(meal_id)
    db = get_db()
    db.execute(
        "UPDATE meals SET cooked = 1 - cooked WHERE id = ? AND user_id = ?", (meal_id, g.user["id"])
    )
    db.commit()
    return redirect(safe_next(url_for("index", week=meal["date"])))
