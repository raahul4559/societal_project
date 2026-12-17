"""Loading and querying the BBMP tree census."""

import csv
import gzip
import math
from pathlib import Path

from flask import current_app
from sqlalchemy import delete, insert, inspect, select

from app.extensions import db
from app.models import CensusTree


DEFAULT_CENSUS_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "census" / "bbmp_trees_2026_07.csv.gz"
)
CSV_HEADER = [
    "object_id",
    "source_tree_id",
    "species_name",
    "ward",
    "status",
    "latitude",
    "longitude",
]
BATCH_SIZE = 5000


class CensusFileError(Exception):
    """The census data file is missing, damaged or not in the expected form."""


def _coordinate(text, limit):
    value = float(text)
    if not math.isfinite(value) or abs(value) > limit:
        raise ValueError(f"coordinate {text!r} is out of range")
    return value


def _read_rows(path):
    try:
        with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle)
            if next(reader, None) != CSV_HEADER:
                raise CensusFileError(f"{path} does not have the census header.")
            for values in reader:
                object_id, tree_id, name, ward, status, latitude, longitude = values
                yield {
                    "id": int(object_id),
                    "source_tree_id": tree_id,
                    "species_name": name,
                    "ward": ward,
                    "status": int(status) if status else None,
                    "latitude": _coordinate(latitude, 90),
                    "longitude": _coordinate(longitude, 180),
                }
    except (OSError, EOFError, ValueError, csv.Error) as error:
        raise CensusFileError(f"Could not read {path}: {error}") from error


def _has_rows():
    return db.session.scalar(select(CensusTree.id).limit(1)) is not None


def load_census(path: Path = DEFAULT_CENSUS_PATH, force: bool = False) -> int:
    """Fill the census table from the data file; return the rows inserted."""
    path = Path(path)
    if not force and _has_rows():
        return 0
    if not path.is_file():
        raise CensusFileError(f"Census data file not found: {path}")

    statement = insert(CensusTree.__table__)
    total = 0
    batch = []
    try:
        # One transaction: an interrupted load leaves the table as it was.
        if force:
            db.session.execute(delete(CensusTree))
        for row in _read_rows(path):
            batch.append(row)
            if len(batch) == BATCH_SIZE:
                db.session.execute(statement, batch)
                total += len(batch)
                batch = []
        if batch:
            db.session.execute(statement, batch)
            total += len(batch)
        db.session.commit()
    except BaseException:
        db.session.rollback()
        raise
    current_app.extensions.pop("census_summary", None)
    return total


def ensure_census_loaded(app, path: Path = DEFAULT_CENSUS_PATH) -> None:
    """Load the census on first start. Problems are reported, never raised."""
    with app.app_context():
        try:
            if not inspect(db.engine).has_table(CensusTree.__tablename__):
                app.logger.warning(
                    "Census not loaded: run 'flask --app run.py db upgrade' first."
                )
                return
            if _has_rows():
                return
            app.logger.info("Loading the tree census. This happens once.")
            app.logger.info("%s census trees loaded.", load_census(path))
        except Exception as error:  # the app must still start
            app.logger.warning("Census not loaded: %s", error)
