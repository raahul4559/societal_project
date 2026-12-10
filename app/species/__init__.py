from flask import Blueprint


species_blueprint = Blueprint("species", __name__, url_prefix="/species")

from app.species import routes
