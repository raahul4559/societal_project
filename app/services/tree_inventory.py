from uuid import uuid4

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import contains_eager

from app.extensions import db
from app.models import Area, Species, Tree


PAGE_SIZE = 20
SORT_COLUMNS = {
    "tree_code": Tree.tree_code,
    "species": Species.scientific_name,
    "area": Area.name,
    "date_recorded": Tree.date_recorded,
}


class CatalogSelectionError(ValueError):
    pass


class TreePersistenceError(RuntimeError):
    pass


def get_catalog_options():
    species = db.session.execute(
        select(Species).order_by(Species.scientific_name)
    ).scalars().all()
    areas = db.session.execute(select(Area).order_by(Area.name)).scalars().all()
    return species, areas


def list_trees(
    *,
    search="",
    species_id=None,
    area_id=None,
    sort="tree_code",
    direction="asc",
    page=1,
):
    statement = (
        select(Tree)
        .join(Tree.species)
        .join(Tree.area)
        .options(contains_eager(Tree.species), contains_eager(Tree.area))
    )
    if search:
        escaped_search = (
            search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        )
        search_pattern = f"%{escaped_search}%"
        statement = statement.where(
            or_(
                Tree.tree_code.ilike(search_pattern, escape="\\"),
                Species.scientific_name.ilike(search_pattern, escape="\\"),
                Species.common_name.ilike(search_pattern, escape="\\"),
            )
        )
    if species_id is not None:
        statement = statement.where(Tree.species_id == species_id)
    if area_id is not None:
        statement = statement.where(Tree.area_id == area_id)

    sort_column = SORT_COLUMNS.get(sort, SORT_COLUMNS["tree_code"])
    order_column = sort_column.desc() if direction == "desc" else sort_column.asc()
    statement = statement.order_by(order_column, Tree.id.asc())
    return db.paginate(
        statement,
        page=page,
        per_page=PAGE_SIZE,
        error_out=False,
    )


def get_tree(tree_id):
    return db.session.get(Tree, tree_id)


def _catalog_references(species_id, area_id):
    species = db.session.get(Species, species_id)
    area = db.session.get(Area, area_id)
    if species is None or area is None:
        raise CatalogSelectionError(
            "The selected species or area is no longer available. "
            "Choose an available option."
        )
    return species, area


def _commit_tree_changes(action):
    try:
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()
        raise TreePersistenceError(
            f"A database constraint prevented this tree record from being {action}."
        ) from error


def create_tree(
    *,
    species_id,
    area_id,
    location_source="unverified",
    latitude,
    longitude,
    date_recorded,
    description=None,
):
    species, area = _catalog_references(species_id, area_id)
    tree = Tree(
        tree_code=f"TT-{uuid4().hex.upper()}",
        species=species,
        area=area,
        location_source=location_source,
        latitude=latitude,
        longitude=longitude,
        date_recorded=date_recorded,
        description=description or None,
    )
    db.session.add(tree)
    _commit_tree_changes("saved")
    return tree


def update_tree(
    tree,
    *,
    species_id,
    area_id,
    location_source="unverified",
    latitude,
    longitude,
    date_recorded,
    description=None,
):
    species, area = _catalog_references(species_id, area_id)
    tree.species = species
    tree.area = area
    tree.location_source = location_source
    tree.latitude = latitude
    tree.longitude = longitude
    tree.date_recorded = date_recorded
    tree.description = description or None
    _commit_tree_changes("updated")
    return tree


def delete_tree(tree):
    db.session.delete(tree)
    _commit_tree_changes("deleted")
