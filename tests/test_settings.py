from werkzeug.security import check_password_hash

from recipe_db.db import get_db


def user(app, user_id=1):
    with app.app_context():
        return get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def test_update_settings(client, auth, app):
    auth.login()
    client.post("/settings/", data={"household_size": "3", "units": "imperial", "week_start": "sunday"})
    u = user(app)
    assert (u["household_size"], u["units"], u["week_start"]) == (3, "imperial", "sunday")
    assert user(app, 2)["household_size"] == 2


def test_invalid_settings_rejected(client, auth, app):
    auth.login()
    response = client.post("/settings/", data={"household_size": "0", "units": "cubits", "week_start": "friday"})
    page = response.data.decode()
    assert "between 1 and 20" in page and "metric or imperial" in page and "Monday or Sunday" in page
    assert user(app)["household_size"] == 2


def test_household_size_drives_calendar(client, auth):
    auth.login()
    client.post("/settings/", data={"household_size": "3", "units": "metric", "week_start": "monday"})
    from datetime import date
    client.post("/meals/new", data={"date": date.today().isoformat(), "meal_type": "dinner",
                                    "title": "Carrot soup", "makes_for": "2"})
    assert "1 more to plan" in client.get("/").data.decode()


def test_change_password(client, auth, app):
    auth.login()
    response = client.post("/settings/password", data={
        "current_password": "wrong", "new_password": "newpassword", "confirm": "newpassword"})
    assert check_password_hash(user(app)["password"], "correct-horse")
    client.post("/settings/password", data={
        "current_password": "correct-horse", "new_password": "newpassword", "confirm": "newpassword"})
    assert check_password_hash(user(app)["password"], "newpassword")
