from collections.abc import Mapping
import os

from flask import Flask

# create and configure the app
def create_app(app_environment=None):
    """Create the app.

    ``app_environment`` may be ``'production'`` (config is loaded from the
    file named by the ``PROD_ENV`` env var), a mapping of config values that
    override the defaults (used by the tests), or ``None`` for development.
    """
    if app_environment == 'production':
        app = Flask(__name__)
        app.config.from_envvar('PROD_ENV')
    else:
        app = Flask(__name__, instance_relative_config=True)
        app.config.from_mapping(
            SECRET_KEY='dev',
            DATABASE='db.sqlite',
        )
        if isinstance(app_environment, Mapping):
            app.config.from_mapping(app_environment)

    # ensure the instance folder exists
    try:
        os.makedirs(app.instance_path)
    except OSError:
        pass


    from . import db
    db.init_app(app)

    from . import auth
    app.register_blueprint(auth.bp)

    from . import home
    app.register_blueprint(home.bp)
    app.add_url_rule('/', endpoint='index')

    return app


if __name__== "__main__":
    app = create_app(os.getenv('FLASK_ENV', 'dev'))
