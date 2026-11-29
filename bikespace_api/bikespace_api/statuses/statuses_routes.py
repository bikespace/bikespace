from http import HTTPStatus

import marshmallow as ma
from better_profanity import profanity
from flask.views import MethodView
from flask_security import auth_required, current_user, roles_accepted
from flask_smorest import abort
from sqlalchemy.exc import IntegrityError

from bikespace_api import db  # type: ignore
from bikespace_api.admin.roles import USER_CAN_MODERATE
from bikespace_api.statuses import statuses_blueprint
from bikespace_api.statuses.statuses_models import (
    BikeParkingStatus,
    SubmissionComment,
    SubmissionStatusUpdate,
    VisibilityStatus,
)
from bikespace_api.statuses.statuses_schemas import (
    BikeParkingStatusSchema,
    SubmissionCommentSchema,
    SubmissionStatusUpdateSchema,
)
from bikespace_api.submissions.submissions_models import Submission

# SHARED SCHEMAS AND HELPERS
# --------------------------


def get_submissions_or_404(submission_ids: list[int]) -> list[Submission]:
    """
    Helper function for routes that require a list of valid submissions.

    Returns a list of Submissions based on the provided list of submission ids. If any of the provided submission ids are not found in the database, the function calls `abort` with status 404 Not Found.
    """

    ids = set(submission_ids)
    submissions = db.session.scalars(
        db.select(Submission).where(Submission.id.in_(ids))
    ).all()
    missing = ids - {s.id for s in submissions}
    if missing:
        abort(
            HTTPStatus.NOT_FOUND,
            message=f"Could not find submissions {', '.join(map(str, sorted(missing)))}",
        )
    return submissions


# STATUS TYPES
# ------------


# TODO change the endpoint and possibly some of the model/schema namings to just "statuses"


@statuses_blueprint.route("/bikeparking-statuses")
class BikeParkingStatuses(MethodView):
    """Bike parking issue status types"""

    @statuses_blueprint.response(HTTPStatus.OK, BikeParkingStatusSchema(many=True))
    def get(self):
        """Return all bike parking status types"""
        return db.session.execute(db.select(BikeParkingStatus)).scalars().all()


# SUBMISSION STATUS UPDATES
# -------------------------


class SubmissionStatusUpdateCreateConfirmationSchema(ma.Schema):
    status = ma.fields.Constant("created")
    submission_status_update_id = ma.fields.Integer()
    submission_ids = ma.fields.List(ma.fields.Integer)


# TODO implement GET and PATCH routes


@statuses_blueprint.route("/status-updates", methods=["POST"])
@statuses_blueprint.arguments(SubmissionStatusUpdateSchema)
@statuses_blueprint.response(
    HTTPStatus.CREATED, SubmissionStatusUpdateCreateConfirmationSchema
)
@statuses_blueprint.doc(
    security=[
        {"apiKeyAuth": []},
    ]
)
@auth_required()
@roles_accepted(*USER_CAN_MODERATE)
def post_submission_status_update(new_data):
    """
    Create a new status update for one or more submissions.

    Authentication is required. The current list of status options as specified by `status_internal_code` can be found by querying `/api/v2/submissions/bikeparking-statuses`.
    """
    profanity.load_censor_words()
    censored_comments = (
        profanity.censor(new_data["comments"]) if new_data.get("comments") else None
    )

    submissions = get_submissions_or_404(new_data["submission_ids"])

    status = (
        db.session.query(BikeParkingStatus)
        .filter_by(internal_code=new_data["status_internal_code"])
        .first()
    )
    if not status:
        abort(
            HTTPStatus.NOT_FOUND,
            message=f"Unable to find a status matching internal code {new_data['status_internal_code']}.",
        )

    try:
        new_submission_status_update = SubmissionStatusUpdate(
            submissions=submissions,
            user_id=current_user.id,
            status_id=status.id,
            status=status,
            comments=censored_comments,
            effective_datetime=new_data["effective_datetime"],
        )
        db.session.add(new_submission_status_update)
        db.session.commit()
        return (
            {
                "status": "created",
                "submission_status_update_id": new_submission_status_update.id,
                "submission_ids": new_data["submission_ids"],
            },
            HTTPStatus.CREATED,
        )
    except IntegrityError:
        db.session.rollback()
        abort(HTTPStatus.INTERNAL_SERVER_ERROR)


# SUBMISSION COMMENT UPDATES
# --------------------------


class SubmissionCommentCreateConfirmationSchema(ma.Schema):
    status = ma.fields.Constant("created")
    submission_comment_id = ma.fields.Integer()
    submission_ids = ma.fields.List(ma.fields.Integer)


# TODO implement GET and PATCH routes


@statuses_blueprint.route("/comments", methods=["POST"])
@statuses_blueprint.arguments(SubmissionCommentSchema)
@statuses_blueprint.response(
    HTTPStatus.CREATED, SubmissionCommentCreateConfirmationSchema
)
@statuses_blueprint.doc(
    security=[
        {},  # authentication optional
        {"apiKeyAuth": []},
    ]
)
def post_submission_comment(new_data):
    """
    Create a new comment-only update for one or more submissions.

    Authentication is optional and allows the user to associate their account with the submission. Only authenticated users with sufficient privileges are able to set the `visibility` parameter of the update.
    """

    # if needed, check if user is allowed to post private comments
    if (
        new_data["visibility"]
        and new_data["visibility"] == VisibilityStatus.PRIVATE
        and not (
            current_user
            and current_user.is_authenticated
            and any(
                role in USER_CAN_MODERATE for role in getattr(current_user, "roles", [])
            )
        )
    ):
        abort(
            HTTPStatus.UNAUTHORIZED,
            message='Insufficient role authorization to post a private comment. Please try again with "visibility"="public" or log in as a user with a sufficient role.',
        )

    profanity.load_censor_words()
    censored_comments = profanity.censor(new_data["comments"])

    submissions = get_submissions_or_404(new_data["submission_ids"])

    try:
        new_submission_comment = SubmissionComment(
            submissions=submissions,
            user_id=current_user.id
            if (current_user and current_user.is_authenticated)
            else None,
            comments=censored_comments,
            effective_datetime=new_data["effective_datetime"],
            visibility=new_data["visibility"],
        )
        db.session.add(new_submission_comment)
        db.session.commit()
        return (
            {
                "status": "created",
                "submission_comment_id": new_submission_comment.id,
                "submission_ids": new_data["submission_ids"],
            },
            HTTPStatus.CREATED,
        )
    except IntegrityError:
        db.session.rollback()
        abort(HTTPStatus.INTERNAL_SERVER_ERROR)
