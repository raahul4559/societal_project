from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, or_, select
from sqlalchemy.orm import contains_eager

from app.extensions import db
from app.models import Area, Species, Tree


REPORT_PAGE_SIZE = 20
CSV_BATCH_SIZE = 500


@dataclass(frozen=True)
class ReportFilters:
    search: str = ""
    species_id: int | None = None
    area_id: int | None = None
    date_from: date | None = None
    date_to: date | None = None

    @property
    def has_filters(self):
        return bool(
            self.search
            or self.species_id
            or self.area_id
            or self.date_from
            or self.date_to
        )


def _filter_conditions(filters):
    conditions = []
    if filters.search:
        escaped_search = (
            filters.search.replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )
        search_pattern = f"%{escaped_search}%"
        conditions.append(
            or_(
                Tree.tree_code.ilike(search_pattern, escape="\\"),
                Species.common_name.ilike(search_pattern, escape="\\"),
                Species.scientific_name.ilike(search_pattern, escape="\\"),
                Area.name.ilike(search_pattern, escape="\\"),
                Area.code.ilike(search_pattern, escape="\\"),
            )
        )
    if filters.species_id is not None:
        conditions.append(Tree.species_id == filters.species_id)
    if filters.area_id is not None:
        conditions.append(Tree.area_id == filters.area_id)
    if filters.date_from is not None:
        conditions.append(Tree.date_recorded >= filters.date_from)
    if filters.date_to is not None:
        conditions.append(Tree.date_recorded <= filters.date_to)
    return tuple(conditions)


def _filtered_tree_query(filters):
    return (
        select(Tree)
        .join(Tree.species)
        .join(Tree.area)
        .options(contains_eager(Tree.species), contains_eager(Tree.area))
        .where(*_filter_conditions(filters))
    )


def get_report_data(filters, *, page):
    conditions = _filter_conditions(filters)
    joined_from = Tree.__table__.join(
        Species.__table__, Tree.species_id == Species.id
    ).join(Area.__table__, Tree.area_id == Area.id)
    total_tree_count = db.session.scalar(
        select(func.count(Tree.id)).select_from(joined_from).where(*conditions)
    ) or 0

    species_rows = db.session.execute(
        select(
            Species.id,
            Species.common_name,
            Species.scientific_name,
            func.count(Tree.id).label("tree_count"),
        )
        .select_from(joined_from)
        .where(*conditions)
        .group_by(Species.id, Species.common_name, Species.scientific_name)
        .order_by(func.count(Tree.id).desc(), Species.scientific_name, Species.id)
    ).all()
    species_population = [
        {
            "id": row.id,
            "common_name": row.common_name,
            "scientific_name": row.scientific_name,
            "tree_count": row.tree_count,
            "share_percent": round(row.tree_count * 100 / total_tree_count, 1)
            if total_tree_count
            else 0,
        }
        for row in species_rows
    ]

    area_rows = db.session.execute(
        select(
            Area.id,
            Area.code,
            Area.name,
            func.count(Tree.id).label("tree_count"),
        )
        .select_from(joined_from)
        .where(*conditions)
        .group_by(Area.id, Area.code, Area.name)
        .order_by(func.count(Tree.id).desc(), Area.name, Area.id)
    ).all()
    area_population = [
        {
            "id": row.id,
            "code": row.code,
            "name": row.name,
            "tree_count": row.tree_count,
            "share_percent": round(row.tree_count * 100 / total_tree_count, 1)
            if total_tree_count
            else 0,
        }
        for row in area_rows
    ]

    pagination = db.paginate(
        _filtered_tree_query(filters).order_by(Tree.tree_code.asc(), Tree.id.asc()),
        page=page,
        per_page=REPORT_PAGE_SIZE,
        error_out=False,
    )
    return {
        "pagination": pagination,
        "total_tree_count": total_tree_count,
        "species_population": species_population,
        "area_population": area_population,
    }


def iter_report_trees(filters):
    statement = _filtered_tree_query(filters).order_by(
        Tree.tree_code.asc(), Tree.id.asc()
    )
    return db.session.execute(
        statement.execution_options(yield_per=CSV_BATCH_SIZE)
    ).scalars()
