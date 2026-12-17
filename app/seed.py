import getpass
import os
import sys
from datetime import date, datetime
from pathlib import Path

import click
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Admin, Area, Species, Tree, TreeObservation
from app.services.census import DEFAULT_CENSUS_PATH, CensusFileError, load_census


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

    @app.cli.command("load-census")
    @click.option("--force", is_flag=True, help="Replace census rows already loaded.")
    @click.option(
        "--path",
        type=click.Path(dir_okay=False, path_type=Path),
        default=DEFAULT_CENSUS_PATH,
        help="Census data file.",
    )
    def load_census_command(force, path):
        """Load the BBMP tree census into its own table."""
        try:
            count = load_census(path, force=force)
        except CensusFileError as error:
            raise click.ClickException(str(error)) from error
        if count:
            click.echo(f"{count} census trees loaded.")
        else:
            click.echo("The census is already loaded. Use --force to reload it.")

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

        species_samples = (
            {
                "scientific_name": "Quercus robur",
                "common_name": "English oak",
                "family": "Fagaceae",
            },
            {
                "scientific_name": "Acer rubrum",
                "common_name": "Red maple",
                "family": "Sapindaceae",
            },
            {
                "scientific_name": "Tilia cordata",
                "common_name": "Littleleaf linden",
                "family": "Malvaceae",
            },
            {
                "scientific_name": "Platanus acerifolia",
                "common_name": "London plane",
                "family": "Platanaceae",
            },
        )
        species_by_name = {}
        for values in species_samples:
            values = {
                **values,
                "description": "Demonstration catalog entry; sample data only.",
            }
            species_by_name[values["scientific_name"]] = _get_or_create(
                Species,
                {"scientific_name": values["scientific_name"]},
                values,
            )

        area_samples = (
            {
                "code": "DEMO-CENTRAL",
                "name": "Demonstration Arboretum",
            },
            {
                "code": "DEMO-RIVER",
                "name": "Demonstration Riverside Grove",
            },
            {
                "code": "DEMO-SOUTH",
                "name": "Demonstration South Grove",
            },
        )
        areas_by_code = {}
        for values in area_samples:
            values = {
                **values,
                "description": "Demonstration management area; sample data only.",
                "geographical_info": "Illustrative area; boundary not surveyed.",
            }
            areas_by_code[values["code"]] = _get_or_create(
                Area,
                {"code": values["code"]},
                values,
            )

        tree_samples = (
            {
                "tree_code": "TT-DEMO-001",
                "scientific_name": "Quercus robur",
                "area_code": "DEMO-CENTRAL",
                "latitude": 40.7128,
                "longitude": -74.0060,
                "date_recorded": date(2026, 1, 15),
            },
            {
                "tree_code": "TT-DEMO-002",
                "scientific_name": "Acer rubrum",
                "area_code": "DEMO-CENTRAL",
                "latitude": 40.7132,
                "longitude": -74.0050,
                "date_recorded": date(2026, 2, 20),
            },
            {
                "tree_code": "TT-DEMO-003",
                "scientific_name": "Tilia cordata",
                "area_code": "DEMO-RIVER",
                "latitude": 40.7141,
                "longitude": -74.0045,
                "date_recorded": date(2026, 3, 5),
            },
            {
                "tree_code": "TT-DEMO-004",
                "scientific_name": "Quercus robur",
                "area_code": "DEMO-SOUTH",
                "latitude": 40.7138,
                "longitude": -74.0067,
                "date_recorded": date(2026, 4, 12),
            },
            {
                "tree_code": "TT-DEMO-005",
                "scientific_name": "Acer rubrum",
                "area_code": "DEMO-RIVER",
                "latitude": 40.7148,
                "longitude": -74.0055,
                "date_recorded": date(2026, 5, 18),
            },
            {
                "tree_code": "TT-DEMO-006",
                "scientific_name": "Platanus acerifolia",
                "area_code": "DEMO-SOUTH",
                "latitude": 40.7147,
                "longitude": -74.0062,
                "date_recorded": date(2026, 6, 22),
            },
        )
        trees_by_code = {}
        for values in tree_samples:
            species = species_by_name[values["scientific_name"]]
            area = areas_by_code[values["area_code"]]
            tree_values = {
                "tree_code": values["tree_code"],
                "species": species,
                "area": area,
                "latitude": values["latitude"],
                "longitude": values["longitude"],
                "date_recorded": values["date_recorded"],
                "description": (
                    "Demonstration record; coordinates are illustrative, "
                    "not field-surveyed."
                ),
                "inventory_status": "present",
                "location_source": "sample",
            }
            tree = _get_or_create(
                Tree,
                {"tree_code": values["tree_code"]},
                tree_values,
            )
            tree.description = tree_values["description"]
            tree.location_source = "sample"
            trees_by_code[values["tree_code"]] = tree

        _get_or_create(
            TreeObservation,
            {
                "tree_id": trees_by_code["TT-DEMO-001"].id,
                "observed_at": datetime(2026, 1, 15, 12, 0),
            },
            {
                "tree": trees_by_code["TT-DEMO-001"],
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

        click.echo(
            "Demo records are ready: 4 sample species, 3 sample areas, "
            "6 sample trees, and 1 observation."
        )
