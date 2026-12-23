from datetime import datetime
from typing import Optional

import sqlalchemy as sa
import sqlalchemy.orm as so
from flask_security.core import RoleMixin, UserMixin

from bikespace_api import db  # type: ignore

roles_users = db.Table(
    "roles_users",
    db.Column("user_id", db.Integer(), db.ForeignKey("user.id")),
    db.Column("role_id", db.Integer(), db.ForeignKey("role.id")),
)


class Role(db.Model, RoleMixin):
    id: so.Mapped[int] = so.mapped_column(primary_key=True)

    name: so.Mapped[str] = so.mapped_column(sa.String(80), unique=True)
    description: so.Mapped[Optional[str]] = so.mapped_column(
        sa.String(255), nullable=True
    )

    users: so.Mapped[list["User"]] = so.relationship(
        "User", secondary=roles_users, back_populates="roles"
    )

    def __str__(self):
        return str(self.name or "")


class User(db.Model, UserMixin):
    """The confirmed_at value indicates when the user confirmed their email."""

    id: so.Mapped[int] = so.mapped_column(primary_key=True)

    # flask-security only allows usernames with unicode letters and numbers
    username: so.Mapped[str] = so.mapped_column(sa.String(255), unique=True)
    first_name: so.Mapped[Optional[str]] = so.mapped_column(
        sa.String(255), nullable=True
    )
    last_name: so.Mapped[Optional[str]] = so.mapped_column(
        sa.String(255), nullable=True
    )
    email: so.Mapped[str] = so.mapped_column(sa.String(255), unique=True)
    password: so.Mapped[str] = so.mapped_column(sa.String(255))
    active: so.Mapped[bool] = so.mapped_column(sa.Boolean)
    confirmed_at: so.Mapped[Optional[datetime]] = so.mapped_column(
        sa.DateTime, nullable=True
    )
    roles: so.Mapped[list["Role"]] = so.relationship(
        "Role", secondary=roles_users, back_populates="users"
    )

    submissions: so.Mapped[list["Submission"]] = so.relationship(back_populates="user")
    submission_status_updates: so.Mapped[list["SubmissionStatusUpdate"]] = (
        so.relationship(back_populates="user")
    )
    submission_comment_updates: so.Mapped[list["SubmissionComment"]] = so.relationship(
        back_populates="user"
    )
    fs_uniquifier: so.Mapped[str] = so.mapped_column(
        sa.String(64), unique=True, nullable=False
    )

    def __str__(self):
        return str(self.username or "")
