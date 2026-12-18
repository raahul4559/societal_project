from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import Area, Species, Tree
from app.models.base import utcnow
from app.services.census import get_census_summary


RECENT_DAYS = 30
RECENT_TREE_LIMIT = 5
TOP_SPECIES_LIMIT = 5


def _share(count, total):
    return round(count * 100 / total, 1) if total else 0


def get_dashboard_data():
    recent_cutoff = utcnow() - timedelta(days=RECENT_DAYS)
    metrics_statement = select(
        select(func.count(Tree.id)).scalar_subquery().label("total_trees"),
        select(func.count(Species.id)).scalar_subquery().label("total_species"),
        select(func.count(Area.id)).scalar_subquery().label("total_areas"),
        select(func.count(Tree.id))
        .where(Tree.created_at >= recent_cutoff)
        .scalar_subquery()
        .label("recent_trees"),
    )
    metrics = db.session.execute(metrics_statement).one()
    managed_tree_count = metrics.total_trees
    census = get_census_summary()
    census_tree_count = int(census["tree_count"] or 0) if census else 0
    stats = {
        "total_trees": managed_tree_count + census_tree_count,
        "managed_trees": managed_tree_count,
        "census_trees": census_tree_count,
        "total_species": metrics.total_species,
        "total_areas": metrics.total_areas,
        "recent_trees": metrics.recent_trees,
        "recent_days": RECENT_DAYS,
    }

    species_rows = db.session.execute(
        select(
            Species.id,
            Species.common_name,
            Species.scientific_name,
            func.count(Tree.id).label("tree_count"),
        )
        .outerjoin(Tree, Tree.species_id == Species.id)
        .group_by(Species.id, Species.common_name, Species.scientific_name)
        .order_by(func.count(Tree.id).desc(), Species.scientific_name, Species.id)
    ).all()
    area_rows = db.session.execute(
        select(
            Area.id,
            Area.code,
            Area.name,
            func.count(Tree.id).label("tree_count"),
        )
        .outerjoin(Tree, Tree.area_id == Area.id)
        .group_by(Area.id, Area.code, Area.name)
        .order_by(func.count(Tree.id).desc(), Area.name, Area.id)
    ).all()

    species_data = [
        {
            "id": row.id,
            "label": row.common_name or row.scientific_name,
            "common_name": row.common_name,
            "scientific_name": row.scientific_name,
            "tree_count": row.tree_count,
            "share_percent": _share(row.tree_count, managed_tree_count),
        }
        for row in species_rows
    ]
    area_summary = [
        {
            "id": row.id,
            "code": row.code,
            "name": row.name,
            "tree_count": row.tree_count,
            "share_percent": _share(row.tree_count, managed_tree_count),
        }
        for row in area_rows
    ]

    recent_trees = db.session.execute(
        select(Tree)
        .options(joinedload(Tree.species), joinedload(Tree.area))
        .order_by(Tree.created_at.desc(), Tree.id.desc())
        .limit(RECENT_TREE_LIMIT)
    ).scalars().all()

    inventory_counts = {"present": 0, "removed": 0}
    location_counts = {"surveyed": 0, "sample": 0, "unverified": 0}
    inventory_rows = db.session.execute(
        select(
            Tree.inventory_status,
            Tree.location_source,
            func.count(Tree.id).label("record_count"),
        ).group_by(Tree.inventory_status, Tree.location_source)
    ).all()
    for row in inventory_rows:
        inventory_counts[row.inventory_status] += row.record_count
        location_counts[row.location_source] += row.record_count

    ranked_species = [species for species in species_data if species["tree_count"]]
    top_species = ranked_species[:TOP_SPECIES_LIMIT]
    top_species_max = top_species[0]["tree_count"] if top_species else 0
    for species in top_species:
        species["relative_bar_percent"] = _share(
            species["tree_count"], top_species_max
        )

    chart_data = {
        "total_trees": managed_tree_count,
        "species": {
            "labels": [item["label"] for item in species_data],
            "counts": [item["tree_count"] for item in species_data],
            "percentages": [item["share_percent"] for item in species_data],
        },
        "areas": {
            "labels": [item["name"] for item in area_summary],
            "counts": [item["tree_count"] for item in area_summary],
        },
    }
    return {
        "dashboard_stats": stats,
        "chart_data": chart_data,
        "recent_trees": recent_trees,
        "top_species": top_species,
        "area_summary": area_summary,
        "inventory_counts": inventory_counts,
        "location_counts": location_counts,
    }
