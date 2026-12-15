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
QUICK_LABELS = ("Leftovers", "Eating out", "Packed lunch", "Takeaway", "Something quick")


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
        "SELECT m.*, r.title AS recipe_title FROM meals m"
        " LEFT JOIN recipes r ON r.id = m.recipe_id"
        " WHERE m.user_id = ? AND m.date BETWEEN ? AND ?"
        " ORDER BY m.date, m.meal_type, m.id",
        (user_id, start.isoformat(), end.isoformat()),
    ).fetchall()


def meal_name(meal):
    return meal["recipe_title"] or meal["label"] or "Untitled"


def leftover_sources(user_id, around, days_back=7, days_forward=21):
    """Recent recipe meals that a leftovers entry can point back to."""
    rows = meals_between(user_id, around - timedelta(days=days_back), around + timedelta(days=days_forward))
    return [m for m in rows if m["recipe_id"] is not None]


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

    recipe_id = form.get("recipe_id") or None
    if recipe_id is not None:
        try:
            recipe_id = int(recipe_id)
        except ValueError:
            recipe_id = None
        row = get_db().execute(
            "SELECT id FROM recipes WHERE id = ? AND user_id = ?", (recipe_id, user["id"])
        ).fetchone()
        if row is None:
            errors.append("That recipe isn't in your collection.")
            recipe_id = None

    label = form.get("label", "").strip()[:120]
    if recipe_id is None and not label:
        errors.append("Pick a recipe or give the meal a label (e.g. “Eating out”).")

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
            "SELECT id FROM meals WHERE id = ? AND user_id = ?", (leftover_of, user["id"])
        ).fetchone()
        if source is None or leftover_of == meal_id:
            errors.append("Leftovers must point to another meal on your calendar.")
            leftover_of = None

    cooked = 0 if form.get("skipped") else 1
    data = dict(date=day.isoformat() if day else "", meal_type=meal_type, recipe_id=recipe_id,
                label=label, makes_for=makes_for, leftover_of=leftover_of, cooked=cooked)
    return data, errors


def safe_next(default):
    target = request.values.get("next", "")
    # Only allow redirects within this site.
    if target.startswith("/") and not target.startswith("//"):
        return target
    return default


def form_context(meal=None):
    anchor = parse_date(meal["date"], date.today()) if meal else date.today()
    return dict(
        meal=meal,
        recipes=list_recipes(g.user["id"]),
        meal_types=MEAL_TYPES,
        quick_labels=QUICK_LABELS,
        leftover_options=leftover_sources(g.user["id"], anchor),
        meal_name=meal_name,
        next_url=safe_next(url_for("index")),
    )


# ---------- views ----------

@bp.route("/")
def index():
    if g.user is None:
        return render_template("landing.html")
    anchor = parse_date(request.args.get("week"), date.today())
    weeks, first, last = build_weeks(g.user, anchor)
    recipes = list_recipes(g.user["id"])
    return render_template(
        "planner/calendar.html",
        weeks=weeks,
        prev_week=(anchor - timedelta(days=7)).isoformat(),
        next_week=(anchor + timedelta(days=7)).isoformat(),
        showing_today=first <= date.today() <= last and request.args.get("week") is None,
        suggestions=get_suggestions(g.user),
        recipes=recipes,
        meal_types=MEAL_TYPES,
        quick_labels=QUICK_LABELS,
        leftover_options=leftover_sources(g.user["id"], first, days_back=7, days_forward=21),
        meal_name=meal_name,
        today=date.today(),
    )


@bp.route("/meals/new", methods=("GET", "POST"))
@login_required
def new_meal():
    if request.method == "POST":
        data, errors = parse_meal_form(request.form, g.user)
        if not errors:
            db = get_db()
            db.execute(
                "INSERT INTO meals (user_id, date, meal_type, recipe_id, label, makes_for, cooked, leftover_of)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (g.user["id"], data["date"], data["meal_type"], data["recipe_id"], data["label"],
                 data["makes_for"], data["cooked"], data["leftover_of"]),
            )
            db.commit()
            flash("Added to the calendar.", "success")
            return redirect(safe_next(url_for("index", week=data["date"])))
        for e in errors:
            flash(e, "error")
        return render_template("planner/meal_form.html", **form_context(data))

    # Pre-fill from the query string, e.g. /meals/new?recipe_id=3 from a recipe page.
    prefill = dict(
        date=request.args.get("date", date.today().isoformat()),
        meal_type=request.args.get("meal_type", "dinner"),
        recipe_id=request.args.get("recipe_id", type=int),
        label="", makes_for=request.args.get("makes_for", g.user["household_size"], type=int),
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
                "UPDATE meals SET date = ?, meal_type = ?, recipe_id = ?, label = ?, makes_for = ?,"
                " cooked = ?, leftover_of = ? WHERE id = ? AND user_id = ?",
                (data["date"], data["meal_type"], data["recipe_id"], data["label"], data["makes_for"],
                 data["cooked"], data["leftover_of"], meal_id, g.user["id"]),
            )
            db.commit()
            flash("Meal updated.", "success")
            return redirect(safe_next(url_for("index", week=data["date"])))
        for e in errors:
            flash(e, "error")
        data["id"] = meal_id
        return render_template("planner/meal_form.html", **form_context(data))
    return render_template("planner/meal_form.html", **form_context(dict(meal)))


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
