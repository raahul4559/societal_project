from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import Area, Species, Tree


class DuplicateCatalogEntry(ValueError):
    pass


class CatalogEntryInUse(ValueError):
    pass


class CatalogPersistenceError(RuntimeError):
    pass


def _clean_optional(value):
    if not value:
        return None
    return value.strip() or None


def _species_name_exists(scientific_name, *, excluding_id=None):
    statement = select(Species.id).where(
        func.lower(func.trim(Species.scientific_name))
        == scientific_name.strip().lower()
    )
    if excluding_id is not None:
        statement = statement.where(Species.id != excluding_id)
    return db.session.execute(statement.limit(1)).scalar_one_or_none() is not None


def _area_code_exists(code, *, excluding_id=None):
    statement = select(Area.id).where(
        func.lower(func.trim(Area.code)) == code.strip().lower()
    )
    if excluding_id is not None:
        statement = statement.where(Area.id != excluding_id)
    return db.session.execute(statement.limit(1)).scalar_one_or_none() is not None


def _save_entry(record, *, duplicate_check, duplicate_message, action):
    db.session.add(record)
    try:
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()
        if duplicate_check():
            raise DuplicateCatalogEntry(duplicate_message) from error
        raise CatalogPersistenceError(
            f"A database constraint prevented this catalog entry from being {action}."
        ) from error
    return record


def list_species():
    counts = (
        select(Tree.species_id, func.count(Tree.id).label("tree_count"))
        .group_by(Tree.species_id)
        .subquery()
    )
    statement = (
        select(Species, func.coalesce(counts.c.tree_count, 0).label("tree_count"))
        .outerjoin(counts, Species.id == counts.c.species_id)
        .order_by(Species.scientific_name, Species.id)
    )
    return db.session.execute(statement).all()


def get_species(species_id):
    return db.session.get(Species, species_id)


def get_species_tree_count(species_id):
    return db.session.scalar(
        select(func.count(Tree.id)).where(Tree.species_id == species_id)
    )


def list_species_trees(species_id):
    statement = (
        select(Tree)
        .where(Tree.species_id == species_id)
        .options(joinedload(Tree.area))
        .order_by(Tree.tree_code, Tree.id)
    )
    return db.session.execute(statement).scalars().all()


def create_species(*, common_name=None, scientific_name, description=None):
    scientific_name = scientific_name.strip()
    duplicate_message = "A species with that scientific name already exists."
    if _species_name_exists(scientific_name):
        raise DuplicateCatalogEntry(duplicate_message)
    species = Species(
        common_name=_clean_optional(common_name),
        scientific_name=scientific_name,
        description=_clean_optional(description),
    )
    return _save_entry(
        species,
        duplicate_check=lambda: _species_name_exists(scientific_name),
        duplicate_message=duplicate_message,
        action="saved",
    )


def update_species(species, *, common_name=None, scientific_name, description=None):
    scientific_name = scientific_name.strip()
    duplicate_message = "A species with that scientific name already exists."
    if _species_name_exists(scientific_name, excluding_id=species.id):
        raise DuplicateCatalogEntry(duplicate_message)
    species.common_name = _clean_optional(common_name)
    species.scientific_name = scientific_name
    species.description = _clean_optional(description)
    return _save_entry(
        species,
        duplicate_check=lambda: _species_name_exists(
            scientific_name, excluding_id=species.id
        ),
        duplicate_message=duplicate_message,
        action="updated",
    )


def delete_species(species):
    tree_count = get_species_tree_count(species.id)
    if tree_count:
        raise CatalogEntryInUse(
            f"Cannot delete {species.scientific_name}: "
            f"{tree_count} registered tree(s) reference this species."
        )
    db.session.delete(species)
    try:
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()
        raise CatalogEntryInUse(
            "This species is referenced by registered trees and cannot be deleted."
        ) from error


def list_areas():
    counts = (
        select(Tree.area_id, func.count(Tree.id).label("tree_count"))
        .group_by(Tree.area_id)
        .subquery()
    )
    statement = (
        select(Area, func.coalesce(counts.c.tree_count, 0).label("tree_count"))
        .outerjoin(counts, Area.id == counts.c.area_id)
        .order_by(Area.name, Area.id)
    )
    return db.session.execute(statement).all()


def get_area(area_id):
    return db.session.get(Area, area_id)


def get_area_tree_count(area_id):
    return db.session.scalar(
        select(func.count(Tree.id)).where(Tree.area_id == area_id)
    )


def list_area_trees(area_id):
    statement = (
        select(Tree)
        .where(Tree.area_id == area_id)
        .options(joinedload(Tree.species))
        .order_by(Tree.tree_code, Tree.id)
    )
    return db.session.execute(statement).scalars().all()


def create_area(
    *, code, name, description=None, geographical_info=None
):
    code = code.strip()
    duplicate_message = "An area with that Area ID / code already exists."
    if _area_code_exists(code):
        raise DuplicateCatalogEntry(duplicate_message)
    area = Area(
        code=code,
        name=name.strip(),
        description=_clean_optional(description),
        geographical_info=_clean_optional(geographical_info),
    )
    return _save_entry(
        area,
        duplicate_check=lambda: _area_code_exists(code),
        duplicate_message=duplicate_message,
        action="saved",
    )


def update_area(
    area, *, code, name, description=None, geographical_info=None
):
    code = code.strip()
    duplicate_message = "An area with that Area ID / code already exists."
    if _area_code_exists(code, excluding_id=area.id):
        raise DuplicateCatalogEntry(duplicate_message)
    area.code = code
    area.name = name.strip()
    area.description = _clean_optional(description)
    area.geographical_info = _clean_optional(geographical_info)
    return _save_entry(
        area,
        duplicate_check=lambda: _area_code_exists(code, excluding_id=area.id),
        duplicate_message=duplicate_message,
        action="updated",
    )


def delete_area(area):
    tree_count = get_area_tree_count(area.id)
    if tree_count:
        raise CatalogEntryInUse(
            f"Cannot delete {area.name}: "
            f"{tree_count} registered tree(s) reference this area."
        )
    db.session.delete(area)
    try:
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()
        raise CatalogEntryInUse(
            "This area is referenced by registered trees and cannot be deleted."
        ) from error
