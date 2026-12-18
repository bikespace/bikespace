from flask_smorest import Blueprint

submissions_blueprint = Blueprint(
    "submissions",
    __name__,
    description="User reports of bicycle parking problems",
)

# register routes with blueprint
# register nested blueprints
from bikespace_api.statuses import statuses_blueprint
from bikespace_api.submissions import submissions_routes

submissions_blueprint.register_blueprint(statuses_blueprint, url_prefix="/submissions")
