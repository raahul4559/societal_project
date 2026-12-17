import math

from flask import jsonify, render_template, request, url_for
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.map import map_blueprint
from app.extensions import db
from app.models import Tree
from app.services.census import census_filter_options, census_in_view
from app.services.tree_inventory import get_catalog_options


def _filter_id(name):
    value = request.args.get(name, "").strip()
    if not value:
        return None, None
    try:
        filter_id = int(value)
    except ValueError:
        return None, f"Invalid {name.replace('_', ' ')} filter."
    if filter_id < 1:
        return None, f"Invalid {name.replace('_', ' ')} filter."
    return filter_id, None


@map_blueprint.get("/")
def index():
    species, areas = get_catalog_options()
    census_species, census_wards = census_filter_options()
    return render_template(
        "map/index.html",
        species_options=species,
        area_options=areas,
        census_species=census_species,
        census_wards=census_wards,
        breadcrumbs=[{"label": "Interactive map"}],
    )


@map_blueprint.get("/trees")
def tree_data():
    species_id, error = _filter_id("species_id")
    if error:
        return jsonify(error=error), 400
    area_id, error = _filter_id("area_id")
    if error:
        return jsonify(error=error), 400

    statement = (
        select(Tree)
        .options(joinedload(Tree.species), joinedload(Tree.area))
        .order_by(Tree.tree_code, Tree.id)
    )
    if species_id is not None:
        statement = statement.where(Tree.species_id == species_id)
    if area_id is not None:
        statement = statement.where(Tree.area_id == area_id)

    trees = db.session.execute(statement).scalars().all()
    return jsonify(
        trees=[
            {
                "tree_id": tree.tree_code,
                "latitude": float(tree.latitude),
                "longitude": float(tree.longitude),
                "species_name": tree.species.common_name
                or tree.species.scientific_name,
                "scientific_name": tree.species.scientific_name,
                "area": tree.area.name,
                "date_recorded": tree.date_recorded.isoformat(),
                "location_source": tree.location_source,
                "detail_url": url_for("trees.detail", tree_id=tree.id),
            }
            for tree in trees
        ]
    )


def _view_bounds():
    """Read the visible map area from the query string; raise ValueError if bad."""
    limits = {"west": 180, "south": 90, "east": 180, "north": 90}
    bounds = {}
    for name, limit in limits.items():
        value = float(request.args.get(name, ""))
        if not math.isfinite(value) or abs(value) > limit:
            raise ValueError(name)
        bounds[name] = value
    zoom = int(request.args.get("zoom", ""))
    if not 0 <= zoom <= 19:
        raise ValueError("zoom")
    if bounds["south"] >= bounds["north"] or bounds["west"] >= bounds["east"]:
        raise ValueError("bounds")
    return {**bounds, "zoom": zoom}


@map_blueprint.get("/census")
def census_data():
    try:
        view = _view_bounds()
    except ValueError:
        return jsonify(error="Invalid map bounds or zoom."), 400
    return jsonify(
        census_in_view(
            **view,
            species=request.args.get("species", ""),
            ward=request.args.get("ward", ""),
        )
    )
