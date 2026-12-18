import csv
import io
from datetime import date

from flask import (
    Response,
    abort,
    render_template,
    request,
    stream_with_context,
    url_for,
)
from sqlalchemy import select

from app.extensions import db
from app.models import CensusTree
from app.reports import reports_blueprint
from app.services.census import (
    census_filter_options,
    get_census_report_data,
    get_census_summary,
)
from app.services.reporting import (
    ReportFilters,
    get_report_data,
    iter_report_trees,
)
from app.services.tree_inventory import get_catalog_options


MAX_SEARCH_LENGTH = 160
CSV_HEADERS = (
    "Tree ID",
    "Species common name",
    "Species scientific name",
    "Area code",
    "Area name",
    "Latitude",
    "Longitude",
    "Date recorded",
    "Planted on",
    "Description",
    "Inventory status",
    "Location source",
    "Created at",
    "Updated at",
)


def _optional_id(name):
    value = request.args.get(name, "").strip()
    if not value:
        return None
    try:
        result = int(value)
    except ValueError:
        abort(400, description=f"Invalid {name.replace('_', ' ')} filter.")
    if result < 1:
        abort(400, description=f"Invalid {name.replace('_', ' ')} filter.")
    return result


def _optional_date(name):
    value = request.args.get(name, "").strip()
    if not value:
        return None
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        abort(400, description=f"Invalid {name.replace('_', ' ')} date.")
    if parsed.isoformat() != value:
        abort(400, description=f"Invalid {name.replace('_', ' ')} date.")
    return parsed


def _read_filters():
    search = request.args.get("q", "").strip()
    if len(search) > MAX_SEARCH_LENGTH:
        abort(400, description="Search must be 160 characters or fewer.")

    filters = ReportFilters(
        search=search,
        species_id=_optional_id("species_id"),
        area_id=_optional_id("area_id"),
        date_from=_optional_date("date_from"),
        date_to=_optional_date("date_to"),
    )
    if (
        filters.date_from is not None
        and filters.date_to is not None
        and filters.date_from > filters.date_to
    ):
        abort(400, description="Start date must be on or before end date.")
    return filters


def _optional_page():
    try:
        page = int(request.args.get("page", "1"))
    except ValueError:
        abort(400, description="Invalid report page.")
    if page < 1:
        abort(400, description="Invalid report page.")
    return page


def _safe_csv_text(value):
    text = "" if value is None else str(value)
    if text and (
        text[0] in "\t\r\n"
        or text.lstrip(" \t\r\n")[:1] in {"=", "+", "-", "@"}
    ):
        return f"'{text}"
    return text


def _csv_stream(filters):
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(CSV_HEADERS)
    yield "\ufeff" + buffer.getvalue()

    buffer.seek(0)
    buffer.truncate(0)
    for tree in iter_report_trees(filters):
        writer.writerow(
            (
                _safe_csv_text(tree.tree_code),
                _safe_csv_text(tree.species.common_name),
                _safe_csv_text(tree.species.scientific_name),
                _safe_csv_text(tree.area.code),
                _safe_csv_text(tree.area.name),
                f"{tree.latitude:.6f}",
                f"{tree.longitude:.6f}",
                tree.date_recorded.isoformat(),
                tree.planted_on.isoformat() if tree.planted_on else "",
                _safe_csv_text(tree.description),
                tree.inventory_status,
                tree.location_source,
                tree.created_at.isoformat(sep=" ", timespec="seconds"),
                tree.updated_at.isoformat(sep=" ", timespec="seconds"),
            )
        )
        yield buffer.getvalue()
        buffer.seek(0)
        buffer.truncate(0)


def _read_census_filters():
    selected_species = request.args.get("species", "").strip()
    selected_ward = request.args.get("ward", "").strip()
    species_options, ward_options = census_filter_options()
    if selected_species and selected_species not in species_options:
        abort(400, description="Invalid census species filter.")
    if selected_ward and selected_ward not in ward_options:
        abort(400, description="Invalid census ward filter.")
    return selected_species, selected_ward, species_options, ward_options


def _census_csv_stream(species, ward):
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(
        (
            "Source record ID",
            "Source tree ID",
            "Species label",
            "Ward",
            "Source status",
            "Latitude",
            "Longitude",
        )
    )
    yield "\ufeff" + buffer.getvalue()
    buffer.seek(0)
    buffer.truncate(0)

    statement = select(CensusTree).order_by(CensusTree.id)
    if species:
        statement = statement.where(CensusTree.species_name == species)
    if ward:
        statement = statement.where(CensusTree.ward == ward)
    records = db.session.execute(
        statement.execution_options(yield_per=500)
    ).scalars()
    for tree in records:
        writer.writerow(
            (
                tree.id,
                _safe_csv_text(tree.source_tree_id),
                _safe_csv_text(tree.species_name),
                _safe_csv_text(tree.ward),
                "" if tree.status is None else tree.status,
                f"{tree.latitude:.6f}",
                f"{tree.longitude:.6f}",
            )
        )
        yield buffer.getvalue()
        buffer.seek(0)
        buffer.truncate(0)


@reports_blueprint.get("/")
def index():
    filters = _read_filters()
    page = _optional_page()
    species_options, area_options = get_catalog_options()
    report_data = get_report_data(filters, page=page)
    return render_template(
        "reports/index.html",
        **report_data,
        filters=filters,
        species_options=species_options,
        area_options=area_options,
        has_filters=filters.has_filters,
        census_summary=get_census_summary(),
        breadcrumbs=[{"label": "Statistics & Reports"}],
    )


@reports_blueprint.get("/census")
def census():
    page = _optional_page()
    selected_species, selected_ward, species_options, ward_options = (
        _read_census_filters()
    )
    report_data = get_census_report_data(
        species=selected_species,
        ward=selected_ward,
        page=page,
    )
    return render_template(
        "reports/census.html",
        **(report_data or {}),
        census_available=report_data is not None,
        selected_species=selected_species,
        selected_ward=selected_ward,
        species_options=species_options,
        ward_options=ward_options,
        has_filters=bool(selected_species or selected_ward),
        breadcrumbs=[
            {"label": "Statistics & Reports", "href": url_for("reports.index")},
            {"label": "BBMP census report"},
        ],
    )


@reports_blueprint.get("/census/export.csv")
def export_census_csv():
    selected_species, selected_ward, _, _ = _read_census_filters()
    response = Response(
        stream_with_context(_census_csv_stream(selected_species, selected_ward)),
        mimetype="text/csv",
    )
    response.headers["Content-Disposition"] = (
        'attachment; filename="bbmp-census-report.csv"'
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@reports_blueprint.get("/export.csv")
def export_csv():
    filters = _read_filters()
    response = Response(
        stream_with_context(_csv_stream(filters)),
        mimetype="text/csv",
    )
    response.headers["Content-Disposition"] = (
        'attachment; filename="treetrack-inventory.csv"'
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response
