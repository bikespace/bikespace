from datetime import UTC, datetime
from enum import Enum
from typing import TYPE_CHECKING, Optional, cast

import sqlalchemy as sa
import sqlalchemy.dialects.postgresql as pg
import sqlalchemy.orm as so

from bikespace_api import BaseModel

if TYPE_CHECKING:
    from bikespace_api.admin.admin_models import User


class IssueType(Enum):
    NOT_PROVIDED = "not_provided"
    FULL = "full"
    DAMAGED = "damaged"
    ABANDONDED = "abandoned"
    OTHER = "other"

    def __str__(self):
        return self.name


class ParkingDuration(Enum):
    MINUTES = "minutes"
    HOURS = "hours"
    OVERNIGHT = "overnight"
    MULTIDAY = "multiday"

    def __str__(self):
        return self.name


class Submission(BaseModel):
    __tablename__ = "bikeparking_submissions"
    __versioned__ = {}  # generate version history log with sqlalchemy-continuum

    id: so.Mapped[int] = so.mapped_column(primary_key=True, autoincrement=True)
    latitude: so.Mapped[float] = so.mapped_column(nullable=False)
    longitude: so.Mapped[float] = so.mapped_column(nullable=False)
    issues: so.Mapped[list[IssueType]] = so.mapped_column(
        pg.ARRAY(sa.Enum(IssueType, create_constraint=False, native_enum=False)),
        nullable=False,
    )
    parking_duration: so.Mapped[ParkingDuration | None] = so.mapped_column(
        sa.Enum(ParkingDuration, create_constraint=False, native_enum=False),
        nullable=True,
    )
    parking_time: so.Mapped[datetime] = so.mapped_column(
        sa.DateTime(timezone=True), nullable=False, default=datetime.now
    )
    comments: so.Mapped[str | None] = so.mapped_column(
        sa.Text,
        default=None,
        nullable=True,
    )
    submitted_datetime: so.Mapped[datetime] = so.mapped_column(
        sa.DateTime(timezone=True), nullable=True
    )
    user_id: so.Mapped[int | None] = so.mapped_column(
        sa.ForeignKey("user.id"), index=True
    )
    user: so.Mapped[Optional["User"]] = so.relationship(back_populates="submissions")

    # __init__ params need to have a default value for revert from deleted state to work with sqlalchemy_continuum
    def __init__(
        self,
        latitude: float | None = None,
        longitude: float | None = None,
        issues: list[IssueType] | None = None,
        parking_duration: ParkingDuration | None = None,
        parking_time: datetime | None = None,
        comments: str | None = None,
        user_id: int | None = None,
    ):
        self.latitude = cast(float, latitude)
        self.longitude = cast(float, longitude)
        self.issues = cast(list[IssueType], issues)
        self.parking_duration = parking_duration
        self.parking_time = cast(datetime, parking_time)
        self.comments = comments
        self.submitted_datetime = datetime.now(UTC)
        self.user_id = user_id
