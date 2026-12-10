import os

from flask import Flask, jsonify, render_template

from config import config_by_name
from app.extensions import csrf, db, login_manager, migrate
from app.models import Admin
from app.seed import register_cli_commands


def create_app(config_object=None):
    app = Flask(__name__)

    if config_object is None:
        environment = os.environ.get("APP_ENV", "development").strip().lower()
        config_object = config_by_name.get(environment)
        if config_object is None:
            supported = ", ".join(sorted(config_by_name))
            raise ValueError(
                f"Unsupported APP_ENV '{environment}'. Choose one of: {supported}."
            )

    app.config.from_object(config_object)

    if not app.config.get("SECRET_KEY") or len(app.config["SECRET_KEY"]) < 32:
        raise RuntimeError("Set SECRET_KEY to a random value of at least 32 characters.")
    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        raise RuntimeError("Set DATABASE_URL in the environment or .env file.")

    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.session_protection = "strong"

    @login_manager.user_loader
    def load_user(user_id):
        try:
            admin_id = int(user_id)
        except (TypeError, ValueError):
            return None
        return db.session.get(Admin, admin_id)

    migrate.init_app(app, db, compare_server_default=True)
    csrf.init_app(app)
    register_cli_commands(app)

    @app.get("/health")
    def health_check():
        return jsonify(status="ok"), 200

    @app.get("/")
    def dashboard():
        return render_template("dashboard.html")

    return app
