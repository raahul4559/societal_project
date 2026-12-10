from flask import Blueprint


map_blueprint = Blueprint("map", __name__, url_prefix="/map")

from app.map import routes
