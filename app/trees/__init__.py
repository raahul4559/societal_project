from flask import Blueprint


trees_blueprint = Blueprint("trees", __name__, url_prefix="/trees")

from app.trees import routes
