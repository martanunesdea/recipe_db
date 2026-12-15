import os
import tempfile

import pytest
from recipe_db import create_app
from recipe_db.auth import hash_password
from recipe_db.db import get_db, import_recipes, init_db

PASSWORD = "correct-horse"


@pytest.fixture
def app():
    db_fd, db_path = tempfile.mkstemp()
    app = create_app({
        "TESTING": True,
        "DATABASE": db_path,
        "SECRET_KEY": "test",
        "WTF_CSRF_ENABLED": False,
        "PASSWORD_HASH_METHOD": "pbkdf2:sha256:1000",  # fast hashing for tests only
    })
    with app.app_context():
        init_db()
        db = get_db()
        for name in ("alice", "bob"):
            db.execute(
                "INSERT INTO users (username, email, password) VALUES (?, ?, ?)",
                (name, f"{name}@example.com", hash_password(PASSWORD)),
            )
        db.commit()
        import_recipes(1, [
            {"title": "Carrot soup", "ingredients": "4 carrots\n1 onion", "instructions": "Chop\nSimmer",
             "tags": "soup, quick", "season": "autumn, winter"},
            {"title": "Tomato pasta", "ingredients": "400g tomatoes\n200g pasta", "instructions": "Boil\nMix"},
        ])
        import_recipes(2, [
            {"title": "Bob's secret stew", "ingredients": "beef\ncarrots", "instructions": "Stew"},
        ])
    yield app
    os.close(db_fd)
    os.unlink(db_path)


@pytest.fixture
def client(app):
    return app.test_client()


class AuthActions:
    def __init__(self, client):
        self._client = client

    def login(self, username="alice", password=PASSWORD):
        return self._client.post("/auth/login", data={"username": username, "password": password})

    def logout(self):
        return self._client.post("/auth/logout")


@pytest.fixture
def auth(client):
    return AuthActions(client)
