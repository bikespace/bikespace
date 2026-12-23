from datetime import UTC, datetime, timedelta

import marshmallow as ma

from bikespace_api.statuses.statuses_models import (
    ModerationStatus,
    StatusName,
    SubmissionUpdateType,
    VisibilityStatus,
)


def not_in_future(value: datetime, *, sync_buffer=1):
    now = datetime.now(UTC) + timedelta(seconds=sync_buffer)
    if value > now:
        raise ma.ValidationError("Datetime cannot be in the future.")


class UserSchema(ma.Schema):
    """Partial schema for User fields used by SubmissionUpdate handling"""

    id = ma.fields.Integer(dump_only=True)
    username = ma.fields.String(allow_none=True)


class SubmissionUpdateSchema(ma.Schema):
    id = ma.fields.Integer(dump_only=True)

    comments = ma.fields.String(validate=ma.validate.Length(max=5000))
    user = ma.fields.Pluck(UserSchema, "username", dump_only=True)
    # Pluck doesn't work cleanly for submission_ids
    # since SubmissionSchema.id is dump-only
    # and the load format would be more complex like [{id: 1}, {id: 2}]
    submission_ids = ma.fields.List(
        ma.fields.Integer(),
        required=True,
        validate=ma.validate.Length(min=1),
    )
    effective_datetime = ma.fields.AwareDateTime(
        format="iso", required=True, validate=not_in_future
    )
    moderation_status = ma.fields.Enum(
        ModerationStatus,
        by_value=ma.fields.String,
        dump_only=True,
        allow_none=True,
    )

    submitted_datetime = ma.fields.AwareDateTime(format="iso", dump_only=True)


class BikeParkingStatusSchema(ma.Schema):
    id = ma.fields.Integer(dump_only=True)

    code = ma.fields.Enum(StatusName, by_value=ma.fields.String)
    label = ma.fields.String()
    internal_code = ma.fields.String()
    description = ma.fields.String()
    hide_by_default = ma.fields.Boolean()

    created_at = ma.fields.AwareDateTime(format="iso", dump_only=True)
    updated_at = ma.fields.AwareDateTime(format="iso", dump_only=True)


class BikeParkingStatusDisplaySchema(BikeParkingStatusSchema):
    """Partial schema for nested BikeParkingStatus fields"""

    class Meta:
        exclude = ("id", "created_at", "updated_at")


class SubmissionStatusUpdateSchema(SubmissionUpdateSchema):
    user = ma.fields.Pluck(UserSchema, "username", required=True, dump_only=True)
    status_internal_code = ma.fields.String(load_only=True, required=True)
    status = ma.fields.Nested(BikeParkingStatusDisplaySchema, dump_only=True)


class SubmissionCommentSchema(SubmissionUpdateSchema):
    comments = ma.fields.String(validate=ma.validate.Length(max=5000), required=True)
    visibility = ma.fields.Enum(
        VisibilityStatus, by_value=ma.fields.String, required=True
    )


class SubmissionUpdateListItemSchema(SubmissionUpdateSchema):
    """Combines fields from both SubmissionStatusUpdateSchema and SubmissionCommentSchema so that they can be shown together in one updates list."""

    type = ma.fields.Enum(
        SubmissionUpdateType,
        by_value=ma.fields.String,
        attribute="update_type",
        dump_only=True,
    )
    status = ma.fields.Nested(BikeParkingStatusDisplaySchema, dump_only=True)
    visibility = ma.fields.Enum(
        VisibilityStatus, by_value=ma.fields.String, dump_only=True
    )
