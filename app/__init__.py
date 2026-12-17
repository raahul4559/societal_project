import os

from flask import Flask, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user

from config import config_by_name
from app.extensions import csrf, db, login_manager, migrate
from app.models import Admin
from app.services.census import get_census_summary
from app.services.dashboard_analytics import get_dashboard_data
from app.seed import register_cli_commands
from app.auth import auth_blueprint
from app.areas import areas_blueprint
from app.map import map_blueprint
from app.reports import reports_blueprint
from app.species import species_blueprint
from app.trees import trees_blueprint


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
    app.register_blueprint(auth_blueprint)
    app.register_blueprint(trees_blueprint)
    app.register_blueprint(species_blueprint)
    app.register_blueprint(areas_blueprint)
    app.register_blueprint(map_blueprint)
    app.register_blueprint(reports_blueprint)

    @login_manager.user_loader
    def load_user(user_id):
        try:
            admin_id = int(user_id)
        except (TypeError, ValueError):
            return None
        return db.session.get(Admin, admin_id)

    @login_manager.unauthorized_handler
    def handle_unauthorized():
        flash("Sign in to continue.", "info")
        return redirect(url_for("auth.login"))

    migrate.init_app(app, db, compare_server_default=True)
    csrf.init_app(app)
    register_cli_commands(app)

    @app.before_request
    def require_admin_for_application_routes():
        public_endpoints = {"auth.login", "health_check", "static"}
        if (
            request.endpoint is not None
            and request.endpoint not in public_endpoints
            and not current_user.is_authenticated
        ):
            return login_manager.unauthorized()

    @app.after_request
    def disable_caching_for_protected_routes(response):
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/health")
    def health_check():
        return jsonify(status="ok"), 200

    @app.get("/settings")
    def settings():
        return render_template(
            "settings/index.html",
            breadcrumbs=[{"label": "Settings"}],
        )

    @app.get("/")
    def dashboard():
        return render_template(
            "dashboard.html",
            census=get_census_summary(),
            **get_dashboard_data(),
        )

    return app
