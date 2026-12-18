from flask import abort, flash, redirect, render_template, request, url_for

from app.areas import areas_blueprint
from app.areas.forms import AreaForm
from app.services.census import get_census_report_data
from app.services.catalog_management import (
    CatalogEntryInUse,
    CatalogPersistenceError,
    DuplicateCatalogEntry,
    create_area,
    delete_area,
    get_area,
    get_area_tree_count,
    list_area_trees,
    list_areas,
    update_area,
)


def _render_form(form, *, mode, area=None, status=200):
    return (
        render_template(
            "areas/form.html",
            form=form,
            mode=mode,
            area=area,
            breadcrumbs=(
                [
                    {"label": "Areas", "href": url_for("areas.index")},
                    {"label": area.name},
                    {"label": "Edit area"},
                ]
                if mode == "edit"
                else [
                    {"label": "Areas", "href": url_for("areas.index")},
                    {"label": "Add area"},
                ]
            ),
        ),
        status,
    )


@areas_blueprint.get("/")
def index():
    census_data = get_census_report_data()
    return render_template(
        "areas/index.html",
        area_records=list_areas(),
        census_wards=census_data["ward_population"] if census_data else [],
        census_record_count=census_data["total"] if census_data else 0,
        breadcrumbs=[{"label": "Areas"}],
    )


@areas_blueprint.route("/new", methods=["GET", "POST"])
def create():
    form = AreaForm()
    if form.validate_on_submit():
        try:
            area = create_area(
                code=form.code.data,
                name=form.name.data,
                description=form.description.data,
                geographical_info=form.geographical_info.data,
            )
        except DuplicateCatalogEntry as error:
            form.code.errors.append(str(error))
            return _render_form(form, mode="create", status=409)
        except CatalogPersistenceError as error:
            flash(str(error), "error")
            return _render_form(form, mode="create", status=409)
        flash(f"{area.name} was added to the areas catalog.", "success")
        return redirect(url_for("areas.detail", area_id=area.id))

    return _render_form(
        form,
        mode="create",
        status=400 if request.method == "POST" else 200,
    )


@areas_blueprint.get("/<int:area_id>")
def detail(area_id):
    area = get_area(area_id)
    if area is None:
        abort(404)
    return render_template(
        "areas/detail.html",
        area=area,
        tree_count=get_area_tree_count(area.id),
        trees=list_area_trees(area.id),
        breadcrumbs=[
            {"label": "Areas", "href": url_for("areas.index")},
            {"label": area.name},
        ],
    )


@areas_blueprint.route("/<int:area_id>/edit", methods=["GET", "POST"])
def edit(area_id):
    area = get_area(area_id)
    if area is None:
        abort(404)
    form = AreaForm(obj=area)
    if form.validate_on_submit():
        try:
            update_area(
                area,
                code=form.code.data,
                name=form.name.data,
                description=form.description.data,
                geographical_info=form.geographical_info.data,
            )
        except DuplicateCatalogEntry as error:
            form.code.errors.append(str(error))
            return _render_form(form, mode="edit", area=area, status=409)
        except CatalogPersistenceError as error:
            flash(str(error), "error")
            return _render_form(form, mode="edit", area=area, status=409)
        flash(f"{area.name} was updated.", "success")
        return redirect(url_for("areas.detail", area_id=area.id))

    return _render_form(
        form,
        mode="edit",
        area=area,
        status=400 if request.method == "POST" else 200,
    )


@areas_blueprint.get("/<int:area_id>/delete")
def confirm_delete(area_id):
    area = get_area(area_id)
    if area is None:
        abort(404)
    return render_template(
        "areas/confirm_delete.html",
        area=area,
        tree_count=get_area_tree_count(area.id),
        breadcrumbs=[
            {"label": "Areas", "href": url_for("areas.index")},
            {"label": area.name, "href": url_for("areas.detail", area_id=area.id)},
            {"label": "Delete area"},
        ],
    )


@areas_blueprint.post("/<int:area_id>/delete")
def remove(area_id):
    area = get_area(area_id)
    if area is None:
        abort(404)
    name = area.name
    try:
        delete_area(area)
    except CatalogEntryInUse as error:
        flash(str(error), "error")
        return redirect(url_for("areas.detail", area_id=area_id))
    flash(f"{name} was removed from the areas catalog.", "success")
    return redirect(url_for("areas.index"))
