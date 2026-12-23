# bikespace_api/bikespace_api/__init__.py

import os

from flask import Flask, redirect, url_for
from flask_admin import Admin
from flask_admin import helpers as admin_helpers
from flask_admin.theme import Bootstrap4Theme
from flask_cors import CORS
from flask_migrate import Migrate
from flask_security.core import RoleMixin, Security, UserMixin
from flask_security.datastore import SQLAlchemyUserDatastore
from flask_smorest import Api
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import CSRFProtect
from sqlalchemy_continuum import make_versioned
from sqlalchemy_continuum.plugins import FlaskPlugin
from werkzeug.middleware.proxy_fix import ProxyFix

make_versioned(plugins=[FlaskPlugin()])

# instantiate the db
db = SQLAlchemy()
migrate = Migrate()


def create_userdatastore(db: SQLAlchemy, user_model: UserMixin, role_model: RoleMixin):
    return SQLAlchemyUserDatastore(db, user_model, role_model)


def create_app(script_info=None):
    # instantiate the app
    app = Flask(__name__)
    CORS(app)
    CSRFProtect(app)

    # handle proxy redirects
    proxy_hops = int(os.getenv("TRUSTED_PROXY_COUNT", "0"))
    if proxy_hops:
        app.wsgi_app = ProxyFix(
            app.wsgi_app, x_for=proxy_hops, x_proto=1, x_host=1, x_port=1
        )

    # set config
    app_settings = os.getenv("APP_SETTINGS")
    app.config.from_object(app_settings)

    # set up extensions
    db.init_app(app)
    migrate.init_app(app, db)
    api = Api(app)

    # set up flask-admin
    from bikespace_api.admin import admin_blueprint
    from bikespace_api.admin.admin_models import Role, User

    api.register_blueprint(admin_blueprint)
    admin = Admin(
        app,
        name="BikeSpace",
        theme=Bootstrap4Theme(base_template="bikespace-admin-base.html"),
    )

    # set up flask-security
    global user_datastore
    user_datastore = create_userdatastore(db, User, Role)
    security = Security(app, user_datastore)

    @security.context_processor
    def security_context_processor():
        return dict(
            admin_base_template=admin.theme.base_template,
            admin_view=admin.index_view,
            theme=admin.theme,
            h=admin_helpers,
            get_url=url_for,
        )

    # add admin views
    from bikespace_api.admin.admin_views import AdminRolesModelView, AdminUsersModelView
    from bikespace_api.statuses.statuses_models import (
        BikeParkingStatus,
        SubmissionComment,
        SubmissionStatusUpdate,
    )
    from bikespace_api.statuses.statuses_views import (
        AdminBikeParkingStatusModelView,
        AdminSubmissionCommentModelView,
        AdminSubmissionStatusUpdateModelView,
    )
    from bikespace_api.submissions.submissions_models import Submission
    from bikespace_api.submissions.submissions_views import AdminSubmissionModelView

    admin.add_view(AdminRolesModelView(Role, db.session))
    admin.add_view(AdminUsersModelView(User, db.session))
    admin.add_view(AdminSubmissionModelView(Submission, db.session))
    admin.add_view(
        AdminBikeParkingStatusModelView(
            BikeParkingStatus, db.session, name="Status Type"
        )
    )
    admin.add_view(
        AdminSubmissionStatusUpdateModelView(
            SubmissionStatusUpdate, db.session, name="Status Update"
        )
    )
    admin.add_view(
        AdminSubmissionCommentModelView(
            SubmissionComment, db.session, name="Comment Update"
        )
    )

    # set up submissions blueprint
    from bikespace_api.statuses import statuses_blueprint
    from bikespace_api.submissions import submissions_blueprint

    api.register_blueprint(submissions_blueprint, url_prefix="/api/v2/")
    api.register_blueprint(statuses_blueprint, url_prefix="/api/v2/submissions/")

    # set up route index redirect
    @app.route("/")
    def api_home_page():
        return redirect("/api/v2/docs/", code=302)

    # shell context for flask cli
    @app.shell_context_processor
    def ctx():
        return {"app": app, "db": db}  # pragma: no cover

    return app
