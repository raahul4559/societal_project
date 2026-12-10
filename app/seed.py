import getpass
import os
import sys
from datetime import date, datetime

import click
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Admin, Area, Species, Tree, TreeObservation


def _get_or_create(model, lookup, values):
    record = model.query.filter_by(**lookup).first()
    if record is None:
        record = model(**values)
        db.session.add(record)
        db.session.flush()
    return record


def register_cli_commands(app):
    @app.cli.command("create-admin")
    @click.option("--username", prompt=True)
    @click.option("--display-name", prompt=True)
    def create_admin(username, display_name):
        """Create an administrator with a prompted, hashed password."""
        username = username.strip()
        display_name = display_name.strip()
        if not username or len(username) > 80:
            raise click.ClickException("Username must be between 1 and 80 characters.")
        if not display_name or len(display_name) > 120:
            raise click.ClickException(
                "Display name must be between 1 and 120 characters."
            )
        if db.session.execute(
            select(Admin.id).where(Admin.username == username)
        ).scalar_one_or_none() is not None:
            raise click.ClickException(
                "An administrator with that username already exists."
            )

        password = click.prompt(
            "Password",
            hide_input=True,
            confirmation_prompt=True,
        )
        admin = Admin(username=username, display_name=display_name)
        try:
            admin.set_password(password)
        except ValueError as error:
            raise click.ClickException(str(error)) from error

        db.session.add(admin)
        try:
            db.session.commit()
        except IntegrityError as error:
            db.session.rollback()
            raise click.ClickException(
                "Admin account could not be created; the username may already be in use."
            ) from error

        click.echo(f"Administrator '{username}' created.")

    @app.cli.command("seed-demo")
    def seed_demo():
        """Insert idempotent TreeTrack demonstration records."""
        admin = Admin.query.filter_by(username="demo-admin").first()
        if admin is None:
            password = os.environ.get("SEED_ADMIN_PASSWORD")
            if not password:
                if not sys.stdin.isatty():
                    raise click.ClickException(
                        "Set SEED_ADMIN_PASSWORD for non-interactive seeding."
                    )
                password = getpass.getpass("Set a password for demo-admin: ")
                confirmation = getpass.getpass("Confirm demo-admin password: ")
                if password != confirmation:
                    raise click.ClickException("The passwords did not match.")
            if not password:
                raise click.ClickException("A non-empty demo admin password is required.")
            admin = Admin(username="demo-admin", display_name="Demo Administrator")
            admin.set_password(password)
            db.session.add(admin)
            db.session.flush()

        species = _get_or_create(
            Species,
            {"scientific_name": "Quercus robur"},
            {
                "scientific_name": "Quercus robur",
                "common_name": "English oak",
                "family": "Fagaceae",
                "description": "Sample species for development.",
            },
        )
        area = _get_or_create(
            Area,
            {"code": "DEMO-CENTRAL"},
            {
                "code": "DEMO-CENTRAL",
                "name": "Demonstration Arboretum",
                "description": "Sample management area for development.",
            },
        )
        tree = _get_or_create(
            Tree,
            {"tree_code": "TT-DEMO-001"},
            {
                "tree_code": "TT-DEMO-001",
                "species": species,
                "area": area,
                "latitude": 40.7128,
                "longitude": -74.0060,
                "date_recorded": date(2026, 1, 15),
                "description": "Sample tree record for development.",
                "inventory_status": "present",
                "location_source": "sample",
            },
        )
        tree.location_source = "sample"
        _get_or_create(
            TreeObservation,
            {"tree_id": tree.id, "observed_at": datetime(2026, 1, 15, 12, 0)},
            {
                "tree": tree,
                "admin": admin,
                "observed_at": datetime(2026, 1, 15, 12, 0),
                "height_m": 8.5,
                "dbh_cm": 24.0,
                "health_status": "healthy",
                "notes": "Initial demonstration observation.",
            },
        )

        try:
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        click.echo("Demo records are ready (demo-admin, Quercus robur, DEMO-CENTRAL, TT-DEMO-001).")
