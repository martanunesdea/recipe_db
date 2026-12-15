from flask import Blueprint, flash, g, redirect, render_template, request, url_for
from werkzeug.security import check_password_hash

from .auth import MIN_PASSWORD_LENGTH, hash_password, login_required
from .db import get_db

bp = Blueprint("settings", __name__, url_prefix="/settings")

UNITS = ("metric", "imperial")
WEEK_STARTS = ("monday", "sunday")


@bp.route("/", methods=("GET", "POST"))
@login_required
def index():
    if request.method == "POST":
        errors = []
        try:
            household_size = int(request.form.get("household_size", ""))
        except ValueError:
            household_size = 0
        if not 1 <= household_size <= 20:
            errors.append("Household size must be between 1 and 20.")
        units = request.form.get("units")
        if units not in UNITS:
            errors.append("Choose metric or imperial.")
        week_start = request.form.get("week_start")
        if week_start not in WEEK_STARTS:
            errors.append("Choose Monday or Sunday.")
        if not errors:
            db = get_db()
            db.execute(
                "UPDATE users SET household_size = ?, units = ?, week_start = ? WHERE id = ?",
                (household_size, units, week_start, g.user["id"]),
            )
            db.commit()
            flash("Settings saved.", "success")
            return redirect(url_for("settings.index"))
        for e in errors:
            flash(e, "error")
    return render_template("settings.html", units=UNITS, week_starts=WEEK_STARTS)


@bp.route("/password", methods=("POST",))
@login_required
def change_password():
    current = request.form.get("current_password", "")
    new = request.form.get("new_password", "")
    if not check_password_hash(g.user["password"], current):
        flash("Your current password is incorrect.", "error")
    elif len(new) < MIN_PASSWORD_LENGTH:
        flash(f"New password must be at least {MIN_PASSWORD_LENGTH} characters.", "error")
    elif new != request.form.get("confirm", ""):
        flash("New passwords don't match.", "error")
    else:
        db = get_db()
        db.execute("UPDATE users SET password = ? WHERE id = ?", (hash_password(new), g.user["id"]))
        db.commit()
        flash("Password changed.", "success")
    return redirect(url_for("settings.index"))
