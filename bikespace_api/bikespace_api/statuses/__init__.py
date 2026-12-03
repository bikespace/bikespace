from flask_smorest import Blueprint

statuses_blueprint = Blueprint(
    "status_updates",
    __name__,
    description="Status and comment updates on user reports of bicycle parking problems",
)

# register routes with blueprint
from bikespace_api.statuses import statuses_routes
