from flask import Blueprint


areas_blueprint = Blueprint("areas", __name__, url_prefix="/areas")

from app.areas import routes
