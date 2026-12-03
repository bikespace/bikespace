from datetime import UTC, datetime
from enum import Enum
from typing import Optional

import sqlalchemy as sa
import sqlalchemy.orm as so

from bikespace_api import db  # type: ignore


class StatusName(Enum):
    ACTION_REQUIRED = "action_required"
    RESOLUTION_PENDING = "resolution_pending"
    RESOLVED_SUCCESS = "resolved_success"
    RESOLVED_INFORMATIONAL = "resolved_informational"
    CLOSED_UNRESOLVED = "closed_unresolved"
    INVALID_SUBMISSION = "invalid_submission"

    def __str__(self):
        return self.name


class SubmissionUpdateType(Enum):
    STATUS_UPDATE = "status_update"
    COMMENT = "comment"


class ModerationStatus(Enum):
    FLAGGED = "flagged"
    BLOCKED = "blocked"

    def __str__(self):
        return self.name


class VisibilityStatus(Enum):
    PUBLIC = "public"
    PRIVATE = "private"

    def __str__(self):
        return self.name


class BikeParkingStatus(db.Model):
    __tablename__ = "bikeparking_statuses"
    __versioned__ = {}

    id: so.Mapped[int] = so.mapped_column(primary_key=True, autoincrement=True)

    code: so.Mapped[StatusName] = so.mapped_column(
        sa.Enum(StatusName, create_constraint=False, native_enum=False),
        nullable=False,
    )
    label: so.Mapped[str] = so.mapped_column(sa.String, nullable=False)
    internal_code: so.Mapped[str] = so.mapped_column(
        sa.String, nullable=False, unique=True
    )
    description: so.Mapped[str] = so.mapped_column(sa.Text, nullable=False)
    hide_by_default: so.Mapped[bool] = so.mapped_column(
        sa.Boolean, nullable=False, default=False
    )

    status_updates: so.Mapped[list["SubmissionStatusUpdate"]] = so.relationship(
        back_populates="status"
    )
    created_at: so.Mapped[datetime] = so.mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),  # pragma: no cover
    )
    updated_at: so.Mapped[datetime] = so.mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),  # pragma: no cover
        onupdate=lambda: datetime.now(UTC),  # pragma: no cover
    )

    def __init__(
        self,
        code: StatusName = None,  # type: ignore
        label: str = None,  # type: ignore
        internal_code: str = None,  # type: ignore
        description: str = None,  # type: ignore
        hide_by_default: bool = False,
    ):
        self.code = code
        self.label = label
        self.internal_code = internal_code
        self.description = description
        self.hide_by_default = hide_by_default
        self.created_at = datetime.now(UTC)
        self.updated_at = datetime.now(UTC)

    def __str__(self):
        return self.internal_code


class SubmissionUpdate:
    """Shared base model for SubmissionComment and SubmissionStatusUpdate"""

    id: so.Mapped[int] = so.mapped_column(primary_key=True, autoincrement=True)

    comments: so.Mapped[str | None] = so.mapped_column(
        sa.Text,
        default=None,
        nullable=True,
    )
    effective_datetime: so.Mapped[datetime] = so.mapped_column(
        sa.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    moderation_status: so.Mapped[ModerationStatus | None] = so.mapped_column(
        sa.Enum(ModerationStatus, create_constraint=False, native_enum=False),
        nullable=True,
    )

    submitted_datetime: so.Mapped[datetime] = so.mapped_column(
        sa.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )

    __table_args__ = (
        sa.CheckConstraint(
            "effective_datetime <= clock_timestamp() + interval '1 minute'",
            name="no_future_effective_datetimes",
        ),
    )


StatusUpdateToSubmission = sa.Table(
    "status_update_submission",
    db.Model.metadata,
    sa.Column(
        "status_update_id",
        sa.ForeignKey("bikeparking_submission_status_updates.id"),
        primary_key=True,
        nullable=False,
    ),
    sa.Column(
        "submission_id",
        sa.ForeignKey("bikeparking_submissions.id"),
        primary_key=True,
        nullable=False,
    ),
)


class SubmissionStatusUpdate(SubmissionUpdate, db.Model):
    """
    Represents a status update about one or more Submissions.

    Inherits from SubmissionUpdate with the following changes:

    - Add specific relationship to submissions via join table
    - Add specific (required) relationship to users
    - Linked to a BikeParkingStatus
    """

    __tablename__ = "bikeparking_submission_status_updates"
    __versioned__ = {}
    update_type: SubmissionUpdateType = SubmissionUpdateType.STATUS_UPDATE

    submissions: so.Mapped[list["Submission"]] = so.relationship(
        secondary=StatusUpdateToSubmission,
        back_populates="status_updates",
    )
    user_id: so.Mapped[int] = so.mapped_column(sa.ForeignKey("user.id"), index=True)
    user: so.Mapped["User"] = so.relationship(
        back_populates="submission_status_updates", lazy="joined"
    )
    status_id: so.Mapped[int] = so.mapped_column(
        sa.ForeignKey("bikeparking_statuses.id"), index=True
    )
    status: so.Mapped[BikeParkingStatus] = so.relationship(
        back_populates="status_updates", lazy="joined"
    )

    @property
    def submission_ids(self) -> list[int]:
        return [s.id for s in self.submissions]


CommentUpdateToSubmission = sa.Table(
    "comment_update_submission",
    db.Model.metadata,
    sa.Column(
        "comment_update_id",
        sa.ForeignKey("bikeparking_submission_comments.id"),
        primary_key=True,
        nullable=False,
    ),
    sa.Column(
        "submission_id",
        sa.ForeignKey("bikeparking_submissions.id"),
        primary_key=True,
        nullable=False,
    ),
)


class SubmissionComment(SubmissionUpdate, db.Model):
    """
    Represents a comment-only update about one or more Submissions.

    Inherits from SubmissionUpdate with the following changes:

    - Add specific relationship to submissions via join table
    - Add specific (optional) relationship to users
    - `comments` are required
    - Add `visibility` flag to allow for private comments for internal admin use
    """

    __tablename__ = "bikeparking_submission_comments"
    __versioned__ = {}
    update_type: SubmissionUpdateType = SubmissionUpdateType.COMMENT

    user_id: so.Mapped[int | None] = so.mapped_column(
        sa.ForeignKey("user.id"), index=True
    )
    user: so.Mapped[Optional["User"]] = so.relationship(
        back_populates="submission_comment_updates", lazy="joined"
    )
    submissions: so.Mapped[list["Submission"]] = so.relationship(
        secondary=CommentUpdateToSubmission,
        back_populates="comment_updates",
    )
    comments: so.Mapped[str] = so.mapped_column(
        sa.Text,
        default=None,
        nullable=False,
    )
    visibility: so.Mapped[VisibilityStatus] = so.mapped_column(
        sa.Enum(VisibilityStatus, create_constraint=False, native_enum=False),
        nullable=False,
        default=VisibilityStatus.PUBLIC,
    )

    @property
    def submission_ids(self) -> list[int]:
        return [s.id for s in self.submissions]
