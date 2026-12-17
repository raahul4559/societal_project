"""Loading and querying the BBMP tree census."""

import csv
import gzip
import math
from pathlib import Path

from flask import current_app
from sqlalchemy import delete, func, insert, inspect, select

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
# Single trees are sent only from this zoom, and only up to this many.
POINT_ZOOM = 17
POINT_LIMIT = 2000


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


def _table_ready():
    """False until the census migration has run."""
    return inspect(db.engine).has_table(CensusTree.__tablename__)


def census_filter_options() -> tuple[list[str], list[str]]:
    """Species names and ward numbers present in the loaded census."""
    if not _table_ready():
        return [], []
    species = db.session.scalars(
        select(CensusTree.species_name)
        .distinct()
        .order_by(CensusTree.species_name)
    ).all()
    wards = db.session.scalars(select(CensusTree.ward).distinct()).all()
    return list(species), sorted(wards, key=lambda ward: (len(ward), ward))


def census_in_view(west, south, east, north, zoom, species=None, ward=None) -> dict:
    """Census trees inside the bounds, grouped unless zoomed in closely."""
    conditions = [
        CensusTree.latitude.between(south, north),
        CensusTree.longitude.between(west, east),
    ]
    if species:
        conditions.append(CensusTree.species_name == species)
    if ward:
        conditions.append(CensusTree.ward == ward)

    total = None
    if zoom >= POINT_ZOOM:
        total = db.session.scalar(
            select(func.count(CensusTree.id)).where(*conditions)
        )

    if total is not None and total <= POINT_LIMIT:
        trees = db.session.scalars(
            select(CensusTree).where(*conditions).order_by(CensusTree.id)
        )
        items = [
            {
                "id": tree.id,
                "tree_id": tree.source_tree_id,
                "species_name": tree.species_name,
                "ward": tree.ward,
                "status": tree.status,
                "latitude": tree.latitude,
                "longitude": tree.longitude,
            }
            for tree in trees
        ]
        return {"mode": "points", "total": total, "items": items}

    # A quarter of a map tile, about 64 pixels on screen. The second term keeps
    # the reply small when the bounds are far wider than the zoom would show.
    cell = max(360 / 2**zoom / 4, (east - west) / 64, (north - south) / 64)
    rows = db.session.execute(
        select(
            func.avg(CensusTree.latitude),
            func.avg(CensusTree.longitude),
            func.count(CensusTree.id),
        )
        .where(*conditions)
        .group_by(
            func.round(CensusTree.latitude / cell),
            func.round(CensusTree.longitude / cell),
        )
    )
    items = [
        {"latitude": float(latitude), "longitude": float(longitude), "count": count}
        for latitude, longitude, count in rows
    ]
    total = sum(item["count"] for item in items)
    return {"mode": "clusters", "total": total, "items": items}


def get_census_summary() -> dict | None:
    """Totals for the dashboard, or None while no census is loaded."""
    cached = current_app.extensions.get("census_summary")
    if cached:
        return cached
    if not _table_ready():
        return None

    total = db.session.scalar(select(func.count(CensusTree.id)))
    if not total:
        return None

    count = func.count(CensusTree.id)
    top_species = db.session.execute(
        select(CensusTree.species_name, count)
        .where(CensusTree.species_name != "Others")
        .group_by(CensusTree.species_name)
        .order_by(count.desc(), CensusTree.species_name)
        .limit(10)
    )
    summary = {
        "total": total,
        "ward_count": db.session.scalar(
            select(func.count(func.distinct(CensusTree.ward)))
        ),
        "others": db.session.scalar(
            select(count).where(CensusTree.species_name == "Others")
        ),
        "top_species": [(name, number) for name, number in top_species],
    }
    current_app.extensions["census_summary"] = summary
    return summary
