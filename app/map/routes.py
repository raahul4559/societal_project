from flask import jsonify, render_template, request, url_for
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.map import map_blueprint
from app.extensions import db
from app.models import Tree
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
    return render_template(
        "map/index.html",
        species_options=species,
        area_options=areas,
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
