import json
import sqlite3

import click
from flask import current_app, g


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"], detect_types=sqlite3.PARSE_DECLTYPES)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(e=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    with current_app.open_resource("schema.sql") as f:
        db.executescript(f.read().decode("utf8"))


def import_recipes(user_id, recipes):
    """Insert a list of recipe dicts into a user's collection. Returns the number added."""
    db = get_db()
    for r in recipes:
        db.execute(
            "INSERT INTO recipes (user_id, title, ingredients, instructions, tags, prep_minutes,"
            " cook_minutes, servings, diet, suggested_meal, season)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                user_id, r["title"], r["ingredients"], r["instructions"], r.get("tags", ""),
                r.get("prep_minutes"), r.get("cook_minutes"), r.get("servings"),
                r.get("diet", ""), r.get("suggested_meal", "any"), r.get("season", ""),
            ),
        )
    db.commit()
    return len(recipes)


@click.command("init-db")
def init_db_command():
    """Clear the existing data and create new tables."""
    if not click.confirm("This deletes all users, recipes and meals. Continue?", default=False):
        return
    init_db()
    click.echo("Initialised the database.")


@click.command("import-recipes")
@click.argument("username")
@click.option("--file", "path", default=None, help="JSON file of recipes (defaults to the bundled seed).")
def import_recipes_command(username, path):
    """Add recipes from a JSON file into USERNAME's collection."""
    user = get_db().execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
    if user is None:
        raise click.ClickException(f"No user called {username!r}. Register in the app first.")
    if path:
        with open(path, encoding="utf-8") as f:
            recipes = json.load(f)
    else:
        with current_app.open_resource("seed/recipes.json") as f:
            recipes = json.loads(f.read().decode("utf8"))
    count = import_recipes(user["id"], recipes)
    click.echo(f"Imported {count} recipes for {username}.")


def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
    app.cli.add_command(import_recipes_command)
