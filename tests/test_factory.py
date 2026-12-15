from recipe_db import create_app


def test_config():
    assert not create_app({"DATABASE": ":memory:"}).testing
    assert create_app({"TESTING": True}).testing


def test_migrates_label_column_to_title(tmp_path):
    import sqlite3
    path = tmp_path / "old.sqlite"
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT);
        CREATE TABLE recipes (id INTEGER PRIMARY KEY, user_id INTEGER, title TEXT);
        CREATE TABLE meals (id INTEGER PRIMARY KEY, user_id INTEGER, recipe_id INTEGER, label TEXT NOT NULL DEFAULT '');
        INSERT INTO recipes VALUES (1, 1, 'Dal');
        INSERT INTO meals VALUES (1, 1, 1, ''), (2, 1, NULL, 'Eating out');
    """)
    db.commit()
    db.close()
    create_app({"TESTING": True, "DATABASE": str(path)})
    db = sqlite3.connect(path)
    assert db.execute("SELECT title FROM meals ORDER BY id").fetchall() == [("Dal",), ("Eating out",)]
    assert db.execute("PRAGMA user_version").fetchone()[0] == 2
