# bikespace_api/bikespace_api/api/submissions.py

import csv
from http import HTTPStatus
from io import StringIO

import marshmallow as ma
from better_profanity import profanity
from flask import Response, make_response, request
from flask.views import MethodView
from flask_security import auth_required, current_user, roles_accepted  # type: ignore
from flask_smorest import abort
from geojson import Feature, FeatureCollection, Point
from sqlalchemy import desc
from sqlalchemy.exc import IntegrityError
from sqlalchemy_continuum import version_class

from bikespace_api import db  # type: ignore
from bikespace_api.admin.roles import USER_CAN_MODERATE
from bikespace_api.statuses.statuses_models import (
    SubmissionComment,
    SubmissionStatusUpdate,
    VisibilityStatus,
)
from bikespace_api.submissions import submissions_blueprint
from bikespace_api.submissions.submissions_models import IssueType, Submission
from bikespace_api.submissions.submissions_schemas import (
    GeoJSONSubmissionsSchema,
    OperationType,
    SubmissionCSVSchema,
    SubmissionDetailSchema,
    SubmissionHistorySchema,
    SubmissionSchema,
)

DEFAULT_OFFSET_LIMIT = 100


# TODO status_updates and comment_updates should only be returned on the single submission endpoint; ideally as a combined "updates" list
# there probably needs to be a way to show some kind of summary stat for number of updates as well as the current status


class SubmissionQueryArgsSchema(ma.Schema):
    limit = ma.fields.Integer()
    offset = ma.fields.Integer()


class PaginationSchema(ma.Schema):
    current_page = ma.fields.Integer(attribute="page")
    total_items = ma.fields.Integer(attribute="total")
    total_pages = ma.fields.Integer(attribute="pages")
    has_next = ma.fields.Boolean()
    has_prev = ma.fields.Boolean()


class PaginatedSubmissionsSchema(ma.Schema):
    submissions = ma.fields.Nested(SubmissionSchema(many=True))
    pagination = ma.fields.Nested(PaginationSchema)


class SubmissionCreateSchema(SubmissionSchema):
    """Add fields to exclude below. `dump_only=True` fields, e.g. id, submitted_datetime are already excluded by default."""

    class Meta:
        exclude = ()


class SubmissionCreateConfirmationSchema(ma.Schema):
    status = ma.fields.String(validate=ma.validate.OneOf(["created", "error"]))
    submission_id = ma.fields.Integer()


@submissions_blueprint.route("/submissions")
class Submissions(MethodView):
    """Main functions for reading and creating user reports of bicycle parking problems"""

    # GET /submissions
    @submissions_blueprint.arguments(
        SubmissionQueryArgsSchema,
        location="query",
    )
    @submissions_blueprint.response(HTTPStatus.OK, PaginatedSubmissionsSchema)
    @submissions_blueprint.alt_response(
        HTTPStatus.OK,
        schema=GeoJSONSubmissionsSchema,
        content_type="application/geo+json",
        success=True,
    )
    @submissions_blueprint.alt_response(
        HTTPStatus.OK,
        schema=SubmissionCSVSchema(many=True),
        content_type="text/csv",
        success=True,
    )
    def get(self, args):
        """Returns a collection of submissions in various formats"""
        accept_header = request.headers.get("Accept")
        if accept_header == "application/geo+json":
            return get_submissions_geo_json()
        elif accept_header == "text/csv":
            return get_submissions_csv()
        else:
            offset = args.get("offset", 1)
            limit = args.get("limit", DEFAULT_OFFSET_LIMIT)
            pagination = Submission.query.order_by(
                desc(Submission.parking_time)  # type: ignore
            ).paginate(page=offset, per_page=limit, count=True)

            return {
                "submissions": pagination.items,
                "pagination": pagination,
            }

    # POST /submissions
    @submissions_blueprint.arguments(SubmissionCreateSchema)
    @submissions_blueprint.response(
        HTTPStatus.CREATED, SubmissionCreateConfirmationSchema
    )
    @submissions_blueprint.doc(
        security=[
            {},  # authentication optional
            {"apiKeyAuth": []},
        ]
    )
    def post(self, new_data):
        """
        Create a new submission

        Authentication is optional and allows the user to associate their account with the submission.
        """
        profanity.load_censor_words()
        censored_comments = profanity.censor(new_data["comments"])
        try:
            new_submission = Submission(
                latitude=new_data["latitude"],
                longitude=new_data["longitude"],
                issues=new_data["issues"],
                parking_duration=new_data["parking_duration"],
                parking_time=new_data["parking_time"],
                comments=censored_comments,
                user_id=current_user.id
                if (current_user and current_user.is_authenticated)
                else None,
            )
            db.session.add(new_submission)
            db.session.commit()
            return (
                {
                    "status": "created",
                    "submission_id": new_submission.id,
                },
                HTTPStatus.CREATED,
            )
        except IntegrityError:
            db.session.rollback()
            abort(HTTPStatus.INTERNAL_SERVER_ERROR)


def get_submissions_geo_json() -> Response:
    """Optional response for GET /submissions. Returns user reports from the bikeparking_submissions table in GeoJSON format without pagination."""
    submissions = Submission.query.all()

    submission_features = [
        Feature(
            geometry=Point((submission.longitude, submission.latitude)),
            properties=submission,
        )
        for submission in submissions
    ]
    feature_collection = FeatureCollection(submission_features)

    # validate with geojson
    feature_collection.errors()

    return_response = Response(
        GeoJSONSubmissionsSchema().dumps(feature_collection),
        HTTPStatus.OK,
        mimetype="application/geo+json",
    )
    return return_response


def get_submissions_csv() -> Response:
    """Optional response for GET /submissions. Returns user reports from the bikeparking_submissions table in CSV format. Also breaks out issue types into separate columns for easier analysis."""

    submissions = Submission.query.order_by(desc(Submission.parking_time)).all()  # type: ignore
    for submission in submissions:
        for issue in IssueType:
            setattr(submission, f"issue_{issue.value}", issue in submission.issues)

    string_io = StringIO()
    writer = csv.DictWriter(
        string_io, fieldnames=SubmissionCSVSchema._declared_fields.keys()
    )
    writer.writeheader()
    writer.writerows(SubmissionCSVSchema(many=True).dump(submissions))  # type: ignore

    return_response = make_response(string_io.getvalue())
    return_response.status = HTTPStatus.OK
    return_response.mimetype = "text/csv"
    return_response.headers["Content-Disposition"] = (
        "attachment; filename=submissions.csv"
    )
    return return_response


class SubmissionUpdateSchema(SubmissionCreateSchema):
    pass


class SubmissionUpdateConfirmationSchema(ma.Schema):
    status = ma.fields.String(validate=ma.validate.OneOf(["updated", "error"]))
    submission_id = ma.fields.Integer()


class SubmissionDeleteConfirmationSchema(ma.Schema):
    status = ma.fields.String(validate=ma.validate.OneOf(["deleted", "error"]))
    submission_id = ma.fields.Integer()


@submissions_blueprint.route("/submissions/<submission_id>")
class SingleSubmission(MethodView):
    """Functions for reading, updating, and deleting a single user report of bicycle parking problems"""

    # GET /submissions/<submission_id>
    # TODO fix N+1 queries: serializing `submission_ids` on each status update and comment lazy-loads that update's `submissions` with a separate query (e.g. load `submissions` with selectin, or read the ids from the join tables); remove the xfail on test_single_query_count_is_constant once fixed
    @submissions_blueprint.response(HTTPStatus.OK, SubmissionDetailSchema)
    @submissions_blueprint.doc(
        security=[
            {},  # authentication optional
            {"apiKeyAuth": []},
        ]
    )
    def get(self, submission_id):
        """Return a single submission using its id"""

        user_is_moderator = (
            current_user
            and current_user.is_authenticated
            and any(
                role in USER_CAN_MODERATE for role in getattr(current_user, "roles", [])
            )
        )
        query = (
            db.select(Submission).where(Submission.id == submission_id)
            if user_is_moderator
            else db.select(Submission)
            .where(Submission.id == submission_id)
            .options(
                db.selectinload(
                    Submission.comment_updates.and_(
                        SubmissionComment.visibility == VisibilityStatus.PUBLIC,
                        SubmissionComment.moderation_status.is_(None),
                    )
                ),
                db.selectinload(
                    Submission.status_updates.and_(
                        SubmissionStatusUpdate.moderation_status.is_(None)
                    )
                ),
            )
        )

        query_result = db.session.scalar(query)
        if query_result is None:
            abort(HTTPStatus.NOT_FOUND, message="Item not found")

        return query_result

    # PATCH /submissions/<submission_id>
    @submissions_blueprint.arguments(SubmissionUpdateSchema(partial=True))
    @submissions_blueprint.response(HTTPStatus.OK, SubmissionUpdateConfirmationSchema)
    @auth_required()
    @roles_accepted(*USER_CAN_MODERATE)
    @submissions_blueprint.doc(security=[{"apiKeyAuth": []}])
    def patch(self, new_data, submission_id):
        """
        Update an existing submission

        Only updates the fields submitted and leaves the other fields untouched. Past values are viewable through the version history endpoint.
        """
        submission = Submission.query.filter_by(id=submission_id).first()
        if submission is None:
            abort(HTTPStatus.NOT_FOUND, message="Item not found")

        try:
            for attr in new_data:
                if attr == "comments":
                    profanity.load_censor_words()
                    censored_comments = profanity.censor(new_data[attr])
                    setattr(submission, attr, censored_comments)
                else:
                    setattr(submission, attr, new_data[attr])

            db.session.add(submission)
            db.session.commit()
            return {"status": "updated", "submission_id": submission.id}

        except IntegrityError:
            db.session.rollback()
            abort(HTTPStatus.INTERNAL_SERVER_ERROR)

    # DELETE /submissions/<submission_id>
    @submissions_blueprint.response(HTTPStatus.OK, SubmissionDeleteConfirmationSchema)
    @auth_required()
    @roles_accepted(*USER_CAN_MODERATE)
    @submissions_blueprint.doc(security=[{"apiKeyAuth": []}])
    def delete(self, submission_id):
        """
        Delete an existing submission

        The submission will still be viewable through the version history endpoint.
        """
        submission = Submission.query.filter_by(id=submission_id).first()
        if submission is None:
            abort(HTTPStatus.NOT_FOUND, message="Item not found")

        try:
            db.session.delete(submission)
            db.session.commit()
            return {"status": "deleted", "submission_id": submission_id}
        except IntegrityError:
            db.session.rollback()
            abort(HTTPStatus.INTERNAL_SERVER_ERROR)


@submissions_blueprint.route("/submissions/<submission_id>/history", methods=["GET"])
@submissions_blueprint.response(HTTPStatus.OK, SubmissionHistorySchema(many=True))
def get_submission_history_with_id(submission_id):
    """Return the history of changes for a submission

    Changed or created values are listed under "changes" with a list for each value containing the original and updated values. The original value for create operations is None.
    """
    SubmissionVersion = version_class(Submission)
    submission_versions_with_id = SubmissionVersion.query.filter_by(
        id=submission_id
    ).order_by(SubmissionVersion.transaction_id)

    output_versions = submission_versions_with_id.all()
    for submission in output_versions:
        submission.operation_description = OperationType(submission.operation_type)

    return output_versions
