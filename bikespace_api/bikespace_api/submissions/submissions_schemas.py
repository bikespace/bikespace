from enum import Enum

import marshmallow as ma

from bikespace_api.statuses.statuses_schemas import BikeParkingStatusSchema
from bikespace_api.submissions.submissions_models import IssueType, ParkingDuration


class OperationType(Enum):
    CREATE = 0
    UPDATE = 1
    DELETE = 2


class UserSchema(ma.Schema):
    """Partial schema for User fields used by Submission handling"""

    id = ma.fields.Integer(dump_only=True)
    username = ma.fields.String(allow_none=True)


class BikeParkingStatusDisplaySchema(BikeParkingStatusSchema):
    class Meta:
        exclude = ("id", "created_at", "updated_at")


class SubmissionSchema(ma.Schema):
    id = ma.fields.Integer(dump_only=True)
    latitude = ma.fields.Float(required=True)
    longitude = ma.fields.Float(required=True)
    issues = ma.fields.List(
        ma.fields.Enum(IssueType, by_value=ma.fields.String),
        required=True,
        validate=ma.validate.Length(max=len(IssueType)),
    )
    parking_duration = ma.fields.Enum(ParkingDuration, by_value=ma.fields.String)
    parking_time = ma.fields.AwareDateTime(format="iso", required=True)
    comments = ma.fields.String(validate=ma.validate.Length(max=5000))
    submitted_datetime = ma.fields.AwareDateTime(
        format="iso", dump_only=True, allow_none=True
    )


class SubmissionSchemaWithVersion(SubmissionSchema):
    version = ma.fields.Integer(dump_only=True, validate=ma.validate.Range(min=1))
    version_history_url = ma.fields.Url(dump_only=True)
    user = ma.fields.Pluck(UserSchema, "username")
    status = ma.fields.Nested(
        BikeParkingStatusDisplaySchema, allow_none=True, dump_default=None
    )
    # TODO is there a way to show all the updates together in one list?
    # TODO remember that private comments need to be gated by permission level
    # status_updates = ma.fields.Nested(SubmissionStatusUpdateSchema, many=True)
    # comment_updates = ma.fields.Nested(SubmissionCommentSchema, many=True)


class SubmissionSchemaWithVersionNoGeometry(SubmissionSchemaWithVersion):
    class Meta:
        exclude = ("latitude", "longitude")


class GeometryPointSchema(ma.Schema):
    type = ma.fields.Constant("Point")
    coordinates = ma.fields.List(
        ma.fields.Float(), validate=ma.validate.Length(equal=2)
    )


class SubmissionGeoJSONFeatureSchema(ma.Schema):
    type = ma.fields.Constant("Feature")
    geometry = ma.fields.Nested(GeometryPointSchema)
    properties = ma.fields.Nested(SubmissionSchemaWithVersionNoGeometry)


class GeoJSONSubmissionsSchema(ma.Schema):
    type = ma.fields.Constant("FeatureCollection")
    features = ma.fields.Nested(SubmissionGeoJSONFeatureSchema(many=True))


SubmissionCSVSchema = ma.Schema.from_dict(
    SubmissionSchemaWithVersion._declared_fields
    | {
        f"issue_{issue.value}": ma.fields.Boolean()
        for issue in IssueType  # pragma: no cover
    },
    name="SubmissionCSVSchema",
)


def get_changeset_fields(schema: type[ma.Schema]) -> type[ma.Schema]:
    """
    Returns a SQLAlchemy-Continuum "changeset" version of a marshmallow Schema. Transforms each field into a two-item list where the value can be the original field time or None.

    The format of changeset values is generally a two-item list with the previous and current value of a property:

    ```python
    # create:
    {"key": [None, 1]}

    # update:
    {"key": [1, 2]}
    ```

    The schema transformation is equivalent to:

    ```python
    # original
    class ExampleSchema(Schema):
        key = fields.Integer()

    # changeset version
    class ExampleChangesetSchema(Schema):
        key = fields.List(
            fields.Integer(allow_none=True),
            validate=validate.Length(equal=2),
        )
    ```
    """
    parent_fields = schema._declared_fields
    for field in parent_fields.values():
        field.allow_none = True
    changeset_fields = {
        k: ma.fields.List(v, validate=ma.validate.Length(equal=2))
        for k, v in parent_fields.items()  # pragma: no cover
    }
    return ma.Schema.from_dict(changeset_fields, name="SubmissionChangesetSchema")  # type: ignore


class SubmissionHistorySchema(ma.Schema):
    version_index = ma.fields.Integer(attribute="index")
    operation_description = ma.fields.Enum(OperationType)
    transaction_user = ma.fields.Integer(
        validate=ma.validate.Range(min=1),
        allow_none=True,
        attribute="transaction.user_id",
    )
    issued_at = ma.fields.NaiveDateTime(format="iso", attribute="transaction.issued_at")
    changes = ma.fields.Nested(
        get_changeset_fields(SubmissionSchema), attribute="changeset"
    )
