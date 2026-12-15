import os

from flask import Flask
from flask_wtf.csrf import CSRFProtect

csrf = CSRFProtect()


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object("recipe_db.config")
    app.config["DATABASE"] = os.path.join(app.instance_path, "recipe_db.sqlite")

    if test_config is None:
        # FLASK_SECRET_KEY, FLASK_DATABASE, FLASK_SESSION_COOKIE_SECURE, ...
        app.config.from_prefixed_env()
    else:
        app.config.from_mapping(test_config)

    if app.config["SECRET_KEY"] == "dev" and not (app.debug or app.testing):
        app.logger.warning("SECRET_KEY is the development default: set FLASK_SECRET_KEY before hosting.")

    os.makedirs(app.instance_path, exist_ok=True)

    csrf.init_app(app)

    from . import db
    db.init_app(app)
    with app.app_context():
        db.migrate()

    from . import auth, planner, recipes, settings
    app.register_blueprint(auth.bp)
    app.register_blueprint(planner.bp)
    app.register_blueprint(recipes.bp)
    app.register_blueprint(settings.bp)
    app.add_url_rule("/", endpoint="index")

    from .filters import register_filters
    register_filters(app)

    return app
