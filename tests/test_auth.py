from flask import g, session

from recipe_db.db import get_db


def register(client, **overrides):
    data = {"username": "carol", "email": "carol@example.com", "password": "longenough",
            "confirm": "longenough"}
    data.update(overrides)
    return client.post("/auth/register", data=data)


def test_register_logs_in_and_hashes_password(client, app):
    response = register(client)
    assert response.headers["Location"] == "/"
    with app.app_context():
        user = get_db().execute("SELECT * FROM users WHERE username = 'carol'").fetchone()
        assert user is not None
        assert user["password"] != "longenough"
        assert user["household_size"] == 2
    with client:
        client.get("/")
        assert g.user["username"] == "carol"


def test_register_rejects_duplicates_and_bad_input(client, app):
    assert b"already registered" in register(client, username="ALICE").data
    assert b"already registered" in register(client, email="alice@example.com").data
    assert b"at least 8" in register(client, password="short", confirm="short").data
    assert b"match" in register(client, confirm="different1").data
    assert b"valid email" in register(client, email="nope").data
    with app.app_context():
        assert get_db().execute("SELECT COUNT(*) FROM users").fetchone()[0] == 2


def test_login_by_username_or_email(client, auth):
    assert auth.login().headers["Location"] == "/"
    with client:
        client.get("/")
        assert session["user_id"] == 1
    auth.logout()
    assert auth.login(username="alice@example.com").headers["Location"] == "/"


def test_login_failure(auth):
    assert b"Incorrect username or password" in auth.login(password="wrong").data
    assert b"Incorrect username or password" in auth.login(username="nobody").data


def test_logout_requires_post_and_clears_session(client, auth):
    auth.login()
    assert client.get("/auth/logout").status_code == 405
    with client:
        auth.logout()
        assert "user_id" not in session


def test_pages_require_login(client):
    for path in ("/recipes/", "/recipes/1", "/recipes/new", "/meals/new", "/settings/"):
        response = client.get(path)
        assert response.status_code == 302
        assert response.headers["Location"].startswith("/auth/login")


def test_landing_page_for_visitors(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Create an account" in response.data
    assert b"Carrot soup" not in response.data
