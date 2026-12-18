from flask import abort, flash, redirect, render_template, request, url_for

from app.services.census import (
    census_filter_options,
    get_census_summary,
    list_census_trees,
)
from app.services.tree_inventory import (
    CatalogSelectionError,
    SORT_COLUMNS,
    TreePersistenceError,
    create_tree,
    delete_tree,
    get_catalog_options,
    get_tree,
    list_trees,
    update_tree,
)
from app.trees import trees_blueprint
from app.trees.forms import TreeForm


def _optional_filter_id(name):
    value = request.args.get(name, "").strip()
    if not value:
        return None
    try:
        filter_id = int(value)
    except ValueError:
        abort(400, description="Invalid inventory filter.")
    if filter_id < 1:
        abort(400, description="Invalid inventory filter.")
    return filter_id


def _form_values(form):
    return {
        "species_id": form.species_id.data,
        "area_id": form.area_id.data,
        "location_source": form.location_source.data,
        "latitude": form.latitude.data,
        "longitude": form.longitude.data,
        "date_recorded": form.date_recorded.data,
        "description": form.description.data,
    }


def _render_tree_form(form, *, mode, tree=None, status=200):
    return (
        render_template(
            "trees/form.html",
            form=form,
            mode=mode,
            tree=tree,
            has_species=len(form.species_id.choices) > 1,
            has_areas=len(form.area_id.choices) > 1,
            breadcrumbs=(
                [
                    {"label": "Tree Inventory", "href": url_for("trees.index")},
                    {"label": "Edit tree"},
                ]
                if mode == "edit"
                else [
                    {"label": "Tree Inventory", "href": url_for("trees.index")},
                    {"label": "Add tree"},
                ]
            ),
        ),
        status,
    )


@trees_blueprint.get("/")
def index():
    search = request.args.get("q", "").strip()
    if len(search) > 60:
        abort(400, description="Tree ID search must be 60 characters or fewer.")

    species_id = _optional_filter_id("species_id")
    area_id = _optional_filter_id("area_id")
    sort = request.args.get("sort", "tree_code")
    if sort not in SORT_COLUMNS:
        abort(400, description="Invalid inventory sort field.")
    direction = request.args.get("direction", "asc").strip().lower()
    if direction not in {"asc", "desc"}:
        abort(400, description="Invalid inventory sort direction.")
    try:
        page = int(request.args.get("page", "1"))
    except ValueError:
        abort(400, description="Invalid inventory page.")
    if page < 1:
        abort(400, description="Invalid inventory page.")

    species, areas = get_catalog_options()
    pagination = list_trees(
        search=search,
        species_id=species_id,
        area_id=area_id,
        sort=sort,
        direction=direction,
        page=page,
    )
    census_summary = get_census_summary()
    census_preview = list_census_trees(page=1)
    sort_links = {
        column: url_for(
            "trees.index",
            q=search or None,
            species_id=species_id,
            area_id=area_id,
            sort=column,
            direction=(
                "desc" if sort == column and direction == "asc" else "asc"
            ),
        )
        for column in ("tree_code", "species", "area", "date_recorded")
    }
    return render_template(
        "trees/index.html",
        pagination=pagination,
        species_options=species,
        area_options=areas,
        search=search,
        selected_species=species_id,
        selected_area=area_id,
        sort=sort,
        direction=direction,
        sort_links=sort_links,
        has_filters=bool(search or species_id or area_id),
        census_summary=census_summary,
        census_preview=census_preview,
    )


@trees_blueprint.get("/census")
def census_index():
    species_options, ward_options = census_filter_options()
    selected_species = request.args.get("species", "").strip()
    selected_ward = request.args.get("ward", "").strip()
    if selected_species and selected_species not in species_options:
        abort(400, description="Invalid census species filter.")
    if selected_ward and selected_ward not in ward_options:
        abort(400, description="Invalid census ward filter.")
    try:
        page = int(request.args.get("page", "1"))
    except ValueError:
        abort(400, description="Invalid census inventory page.")
    if page < 1:
        abort(400, description="Invalid census inventory page.")

    pagination = list_census_trees(
        species=selected_species,
        ward=selected_ward,
        page=page,
    )
    return render_template(
        "trees/census.html",
        pagination=pagination,
        species_options=species_options,
        ward_options=ward_options,
        selected_species=selected_species,
        selected_ward=selected_ward,
        has_filters=bool(selected_species or selected_ward),
    )


@trees_blueprint.route("/new", methods=["GET", "POST"])
def create():
    form = TreeForm()
    if form.validate_on_submit():
        try:
            tree = create_tree(**_form_values(form))
        except (CatalogSelectionError, TreePersistenceError) as error:
            flash(str(error), "error")
            return _render_tree_form(form, mode="create", status=409)
        flash(f"Tree {tree.tree_code} was added to the inventory.", "success")
        return redirect(url_for("trees.detail", tree_id=tree.id))

    return _render_tree_form(
        form,
        mode="create",
        status=400 if request.method == "POST" else 200,
    )


@trees_blueprint.get("/<int:tree_id>")
def detail(tree_id):
    tree = get_tree(tree_id)
    if tree is None:
        abort(404)
    return render_template(
        "trees/detail.html",
        tree=tree,
        breadcrumbs=[
            {"label": "Tree Inventory", "href": url_for("trees.index")},
            {"label": tree.tree_code},
        ],
    )


@trees_blueprint.route("/<int:tree_id>/edit", methods=["GET", "POST"])
def edit(tree_id):
    tree = get_tree(tree_id)
    if tree is None:
        abort(404)
    form = TreeForm(obj=tree)
    if form.validate_on_submit():
        try:
            update_tree(tree, **_form_values(form))
        except (CatalogSelectionError, TreePersistenceError) as error:
            flash(str(error), "error")
            return _render_tree_form(form, mode="edit", tree=tree, status=409)
        flash(f"Tree {tree.tree_code} was updated.", "success")
        return redirect(url_for("trees.detail", tree_id=tree.id))

    return _render_tree_form(
        form,
        mode="edit",
        tree=tree,
        status=400 if request.method == "POST" else 200,
    )


@trees_blueprint.get("/<int:tree_id>/delete")
def confirm_delete(tree_id):
    tree = get_tree(tree_id)
    if tree is None:
        abort(404)
    return render_template(
        "trees/confirm_delete.html",
        tree=tree,
        breadcrumbs=[
            {"label": "Tree Inventory", "href": url_for("trees.index")},
            {"label": tree.tree_code, "href": url_for("trees.detail", tree_id=tree.id)},
            {"label": "Delete tree"},
        ],
    )


@trees_blueprint.post("/<int:tree_id>/delete")
def remove(tree_id):
    tree = get_tree(tree_id)
    if tree is None:
        abort(404)
    tree_code = tree.tree_code
    try:
        delete_tree(tree)
    except TreePersistenceError as error:
        flash(str(error), "error")
        return redirect(url_for("trees.detail", tree_id=tree_id))
    flash(
        f"Tree {tree_code} and its linked observations were deleted.",
        "success",
    )
    return redirect(url_for("trees.index"))
