from collections import Counter
from datetime import date

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from .auth import login_required
from .db import get_db

bp = Blueprint("recipes", __name__, url_prefix="/recipes")

SUGGESTED_MEALS = ("any", "lunch", "dinner")
DIET_OPTIONS = ("vegetarian", "vegan", "pescatarian", "meat", "fish", "gluten-free", "dairy-free")
SEASON_OPTIONS = ("spring", "summer", "autumn", "winter", "all year", "christmas")
SEARCH_FIELDS = ("title", "ingredients", "instructions", "tags", "diet", "season")


# ---------- data access ----------

def get_recipe(recipe_id, user_id=None):
    """Fetch one of the current user's recipes, or 404 (never reveals other users' recipes)."""
    user_id = user_id if user_id is not None else g.user["id"]
    recipe = get_db().execute(
        "SELECT * FROM recipes WHERE id = ? AND user_id = ?", (recipe_id, user_id)
    ).fetchone()
    if recipe is None:
        abort(404)
    return recipe


def list_recipes(user_id):
    return get_db().execute(
        "SELECT * FROM recipes WHERE user_id = ? ORDER BY title COLLATE NOCASE", (user_id,)
    ).fetchall()


def search_terms(query):
    """Split a search into words and loosely singularise them, so 'carrots' finds 'carrot'."""
    terms = []
    for word in query.lower().split():
        if len(word) > 3 and word.endswith("oes"):
            word = word[:-2]
        elif len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        terms.append(word)
    return terms


def search_recipes(user_id, query):
    """Every word must appear somewhere in the recipe (title, ingredients, instructions, ...)."""
    terms = search_terms(query)
    if not terms:
        return list_recipes(user_id)
    clauses, params = [], [user_id]
    for term in terms:
        escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        clauses.append("(" + " OR ".join(f"{f} LIKE ? ESCAPE '\\'" for f in SEARCH_FIELDS) + ")")
        params.extend([f"%{escaped}%"] * len(SEARCH_FIELDS))
    sql = (
        "SELECT * FROM recipes WHERE user_id = ? AND " + " AND ".join(clauses)
        + " ORDER BY title COLLATE NOCASE"
    )
    return get_db().execute(sql, params).fetchall()


def split_tags(tags):
    return [t.strip() for t in (tags or "").replace("\n", ",").split(",") if t.strip()]


def popular_tags(recipes, limit=10):
    counts = Counter()
    for r in recipes:
        counts.update(t.lower() for t in split_tags(r["tags"]))
        if r["diet"]:
            counts[r["diet"].lower()] += 1
    return [t for t, _ in counts.most_common(limit)]


def recipe_history(recipe_id, user_id):
    return get_db().execute(
        "SELECT MAX(date) AS last_cooked, COUNT(*) AS times FROM meals"
        " WHERE recipe_id = ? AND user_id = ? AND cooked = 1 AND date <= ?",
        (recipe_id, user_id, date.today().isoformat()),
    ).fetchone()


def _optional_int(value, name, errors, lo=0, hi=10000):
    value = (value or "").strip()
    if not value:
        return None
    try:
        n = int(value)
    except ValueError:
        errors.append(f"{name} must be a whole number.")
        return None
    if not lo <= n <= hi:
        errors.append(f"{name} must be between {lo} and {hi}.")
        return None
    return n


def parse_recipe_form(form):
    errors = []
    data = {
        "title": form.get("title", "").strip(),
        "ingredients": form.get("ingredients", "").strip(),
        "instructions": form.get("instructions", "").strip(),
        "tags": ", ".join(split_tags(form.get("tags", ""))),
        "diet": form.get("diet", "").strip().lower(),
        "season": form.get("season", "").strip().lower(),
        "suggested_meal": form.get("suggested_meal", "any"),
    }
    if not data["title"]:
        errors.append("Title is required.")
    if not data["ingredients"]:
        errors.append("Ingredients are required.")
    if not data["instructions"]:
        errors.append("Instructions are required.")
    if data["suggested_meal"] not in SUGGESTED_MEALS:
        data["suggested_meal"] = "any"
    data["prep_minutes"] = _optional_int(form.get("prep_minutes"), "Prep time", errors)
    data["cook_minutes"] = _optional_int(form.get("cook_minutes"), "Cook time", errors)
    data["servings"] = _optional_int(form.get("servings"), "Servings", errors, lo=1, hi=100)
    return data, errors


FIELDS = ("title", "ingredients", "instructions", "tags", "prep_minutes", "cook_minutes",
          "servings", "diet", "suggested_meal", "season")


def form_context(recipe=None):
    return dict(recipe=recipe, suggested_meals=SUGGESTED_MEALS, diet_options=DIET_OPTIONS,
                season_options=SEASON_OPTIONS)


# ---------- views ----------

@bp.route("/")
@login_required
def index():
    query = request.args.get("q", "").strip()
    all_recipes = list_recipes(g.user["id"])
    results = search_recipes(g.user["id"], query) if query else all_recipes
    return render_template(
        "recipes/index.html", recipes=results, query=query, tags=popular_tags(all_recipes),
        total=len(all_recipes),
    )


@bp.route("/new", methods=("GET", "POST"))
@login_required
def create():
    if request.method == "POST":
        data, errors = parse_recipe_form(request.form)
        if not errors:
            db = get_db()
            cur = db.execute(
                f"INSERT INTO recipes (user_id, {', '.join(FIELDS)}) VALUES (?{', ?' * len(FIELDS)})",
                (g.user["id"], *(data[f] for f in FIELDS)),
            )
            db.commit()
            flash("Recipe added.", "success")
            return redirect(url_for("recipes.view", recipe_id=cur.lastrowid))
        for e in errors:
            flash(e, "error")
        return render_template("recipes/form.html", **form_context(data))
    return render_template("recipes/form.html", **form_context())


@bp.route("/<int:recipe_id>")
@login_required
def view(recipe_id):
    recipe = get_recipe(recipe_id)
    return render_template(
        "recipes/view.html", recipe=recipe, tags=split_tags(recipe["tags"]),
        history=recipe_history(recipe_id, g.user["id"]),
    )


@bp.route("/<int:recipe_id>/edit", methods=("GET", "POST"))
@login_required
def edit(recipe_id):
    recipe = get_recipe(recipe_id)
    if request.method == "POST":
        data, errors = parse_recipe_form(request.form)
        if not errors:
            db = get_db()
            db.execute(
                f"UPDATE recipes SET {', '.join(f + ' = ?' for f in FIELDS)}, updated_at = CURRENT_TIMESTAMP"
                " WHERE id = ? AND user_id = ?",
                (*(data[f] for f in FIELDS), recipe_id, g.user["id"]),
            )
            db.commit()
            flash("Recipe updated.", "success")
            return redirect(url_for("recipes.view", recipe_id=recipe_id))
        for e in errors:
            flash(e, "error")
        data["id"] = recipe_id
        return render_template("recipes/form.html", **form_context(data))
    return render_template("recipes/form.html", **form_context(recipe))


@bp.route("/<int:recipe_id>/delete", methods=("POST",))
@login_required
def delete(recipe_id):
    recipe = get_recipe(recipe_id)
    db = get_db()
    # Keep calendar history readable: meals that used this recipe keep its name as their label.
    db.execute(
        "UPDATE meals SET label = ? WHERE recipe_id = ? AND user_id = ? AND label = ''",
        (recipe["title"], recipe_id, g.user["id"]),
    )
    db.execute("DELETE FROM recipes WHERE id = ? AND user_id = ?", (recipe_id, g.user["id"]))
    db.commit()
    flash(f"Deleted “{recipe['title']}”.", "success")
    return redirect(url_for("recipes.index"))
