from flask import abort, flash, redirect, render_template, request, url_for

from app.services.census import get_census_report_data
from app.services.catalog_management import (
    CatalogEntryInUse,
    CatalogPersistenceError,
    DuplicateCatalogEntry,
    create_species,
    delete_species,
    get_species,
    get_species_tree_count,
    list_species,
    list_species_trees,
    update_species,
)
from app.species import species_blueprint
from app.species.forms import SpeciesForm


def _render_form(form, *, mode, species=None, status=200):
    return (
        render_template(
            "species/form.html",
            form=form,
            mode=mode,
            species=species,
            breadcrumbs=(
                [
                    {"label": "Species", "href": url_for("species.index")},
                    {"label": species.scientific_name},
                    {"label": "Edit species"},
                ]
                if mode == "edit"
                else [
                    {"label": "Species", "href": url_for("species.index")},
                    {"label": "Add species"},
                ]
            ),
        ),
        status,
    )


@species_blueprint.get("/")
def index():
    census_data = get_census_report_data()
    return render_template(
        "species/index.html",
        species_records=list_species(),
        census_species=census_data["species_population"] if census_data else [],
        census_record_count=census_data["total"] if census_data else 0,
        breadcrumbs=[{"label": "Species"}],
    )


@species_blueprint.route("/new", methods=["GET", "POST"])
def create():
    form = SpeciesForm()
    if form.validate_on_submit():
        try:
            species = create_species(
                common_name=form.common_name.data,
                scientific_name=form.scientific_name.data,
                description=form.description.data,
            )
        except DuplicateCatalogEntry as error:
            form.scientific_name.errors.append(str(error))
            return _render_form(form, mode="create", status=409)
        except CatalogPersistenceError as error:
            flash(str(error), "error")
            return _render_form(form, mode="create", status=409)
        flash(f"{species.scientific_name} was added to the species catalog.", "success")
        return redirect(url_for("species.detail", species_id=species.id))

    return _render_form(
        form,
        mode="create",
        status=400 if request.method == "POST" else 200,
    )


@species_blueprint.get("/<int:species_id>")
def detail(species_id):
    species = get_species(species_id)
    if species is None:
        abort(404)
    return render_template(
        "species/detail.html",
        species=species,
        tree_count=get_species_tree_count(species.id),
        trees=list_species_trees(species.id),
        breadcrumbs=[
            {"label": "Species", "href": url_for("species.index")},
            {"label": species.scientific_name},
        ],
    )


@species_blueprint.route("/<int:species_id>/edit", methods=["GET", "POST"])
def edit(species_id):
    species = get_species(species_id)
    if species is None:
        abort(404)
    form = SpeciesForm(obj=species)
    if form.validate_on_submit():
        try:
            update_species(
                species,
                common_name=form.common_name.data,
                scientific_name=form.scientific_name.data,
                description=form.description.data,
            )
        except DuplicateCatalogEntry as error:
            form.scientific_name.errors.append(str(error))
            return _render_form(form, mode="edit", species=species, status=409)
        except CatalogPersistenceError as error:
            flash(str(error), "error")
            return _render_form(form, mode="edit", species=species, status=409)
        flash(f"{species.scientific_name} was updated.", "success")
        return redirect(url_for("species.detail", species_id=species.id))

    return _render_form(
        form,
        mode="edit",
        species=species,
        status=400 if request.method == "POST" else 200,
    )


@species_blueprint.get("/<int:species_id>/delete")
def confirm_delete(species_id):
    species = get_species(species_id)
    if species is None:
        abort(404)
    return render_template(
        "species/confirm_delete.html",
        species=species,
        tree_count=get_species_tree_count(species.id),
        breadcrumbs=[
            {"label": "Species", "href": url_for("species.index")},
            {
                "label": species.scientific_name,
                "href": url_for("species.detail", species_id=species.id),
            },
            {"label": "Delete species"},
        ],
    )


@species_blueprint.post("/<int:species_id>/delete")
def remove(species_id):
    species = get_species(species_id)
    if species is None:
        abort(404)
    scientific_name = species.scientific_name
    try:
        delete_species(species)
    except CatalogEntryInUse as error:
        flash(str(error), "error")
        return redirect(url_for("species.detail", species_id=species_id))
    flash(f"{scientific_name} was removed from the species catalog.", "success")
    return redirect(url_for("species.index"))
