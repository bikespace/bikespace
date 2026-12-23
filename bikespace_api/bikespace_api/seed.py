"""Shared seed data used by both manage.py (seed_dev_db) and the pytest session fixture.

Keep this as the source of truth for canonical test/dev submissions and users. Make sure to keep the following files synced to changes in this file:

- bikespace_frontend/e2etests/constants.ts
"""

from datetime import UTC, datetime

from flask_security.utils import hash_password

from bikespace_api import create_userdatastore, db
from bikespace_api.admin.admin_models import Role, User
from bikespace_api.admin.roles import ApplicationRoles
from bikespace_api.statuses.statuses_models import (
    BikeParkingStatus,
    ModerationStatus,
    StatusName,
    SubmissionComment,
    SubmissionStatusUpdate,
    VisibilityStatus,
)
from bikespace_api.submissions.submissions_models import (
    IssueType,
    ParkingDuration,
    Submission,
)

admin_user = {
    "username": "adminuser",
    "first_name": "Admin",
    "last_name": "User",
    "email": "admin@example.com",
    "password": "admin",
    "roles": [ApplicationRoles.USER, ApplicationRoles.SUPERUSER],
}
non_admin_user = {
    "username": "nonadminuser",
    "first_name": "Not an Admin",
    "last_name": "User",
    "email": "notanadmin@example.com",
    "password": "notanadmin",
    "roles": [ApplicationRoles.USER],
}
editor_user = {
    "username": "editoruser",
    "first_name": "Editor",
    "last_name": "User",
    "email": "editor@example.com",
    "password": "editor",
    "roles": [ApplicationRoles.USER, ApplicationRoles.EDITOR],
}
SEED_USERS = {
    "admin_user": admin_user,
    "non_admin_user": non_admin_user,
    "editor_user": editor_user,
}

# BikeParkingStatus fields:
# (code, label, internal_code, description, hide_by_default)
BIKEPARKING_STATUSES = [
    (
        StatusName.ACTION_REQUIRED,
        "New report",
        "new_report",
        "Issue has been reported but no action taken yet",
        False,
    ),
    (
        StatusName.ACTION_REQUIRED,
        "Needs survey",
        "needs_survey",
        "Nature of issue is unclear from report details; area should be surveyed in-person",
        False,
    ),
    (
        StatusName.RESOLUTION_PENDING,
        "Reported to City",
        "reported_to_city",
        "Issue has been reported to the City of Toronto",
        False,
    ),
    (
        StatusName.RESOLUTION_PENDING,
        "Reported to Operator",
        "reported_to_operator",
        "Issue has been reported to the organization or person responsible for maintaining the bicycle parking",
        False,
    ),
    (
        StatusName.RESOLUTION_PENDING,
        "Resolution pending",
        "resolution_pending",
        "Operator/city has initiated but not completed the process to resolve the issue",
        False,
    ),
    (
        StatusName.RESOLVED_SUCCESS,
        "Resolved",
        "resolved",
        "Issue reported by the user was fully resolved with some action taken",
        False,
    ),
    (
        StatusName.RESOLVED_SUCCESS,
        "Partially resolved",
        "partially_resolved",
        "Issue was partially resolved; original issue closed, new issue opened for permanent fix",
        False,
    ),
    (
        StatusName.RESOLVED_INFORMATIONAL,
        "Noted for information",
        "noted_for_information",
        "Issue does not require specific action; helps indicate a broader pattern",
        False,
    ),
    (
        StatusName.CLOSED_UNRESOLVED,
        "Archived",
        "archived",
        "Issue closed; no recent action taken",
        True,
    ),
    (
        StatusName.CLOSED_UNRESOLVED,
        "Unable to resolve",
        "unable_to_resolve",
        "Action taken but did not resolve the issue; no additional actions planned",
        False,
    ),
    (
        StatusName.RESOLVED_INFORMATIONAL,
        "App feedback",
        "app_feedback",
        "About the app, not about bike parking",
        False,
    ),
    (
        StatusName.ACTION_REQUIRED,
        "Data caution",
        "data_caution",
        "Unclear whether this is a valid issue report; extra scrutiny applied",
        False,
    ),
    (
        StatusName.INVALID_SUBMISSION,
        "Data invalid",
        "data_invalid",
        "Not a valid issue report, e.g. a duplicate or test entry",
        True,
    ),
    (
        StatusName.INVALID_SUBMISSION,
        "Duplicate report",
        "duplicate_report",
        "Same submission as a previously submitted report",
        True,
    ),
]


def seed_user_roles() -> dict[ApplicationRoles, Role]:
    """Seed the three user roles. Requires an active app context."""
    roles = {}
    for role_name in (
        ApplicationRoles.USER,
        ApplicationRoles.EDITOR,
        ApplicationRoles.SUPERUSER,
    ):
        role = db.session.query(Role).filter_by(name=role_name).first()
        if role is None:
            role = Role(name=role_name)
            db.session.add(role)
            db.session.commit()
        roles[role_name] = role
    return roles


def seed_users(user_datastore) -> dict[str, User]:
    """Seed the three users (admin, non-admin, and editor). Requires an active app context, user_datastore, and seeded roles."""
    instantiated_users = {}
    for key, user in SEED_USERS.items():
        instantiated_users[key] = user_datastore.create_user(
            username=user["username"],
            first_name=user["first_name"],
            last_name=user["last_name"],
            email=user["email"],
            password=hash_password(user["password"]),
            roles=list(user["roles"]),
        )
    db.session.commit()
    return instantiated_users


def seed_submissions(users) -> dict[str, Submission]:
    """Seed the four submissions. Requires an active app context and users."""
    submission_1 = Submission(
        43.6532,
        -79.3832,
        [IssueType.ABANDONDED],
        ParkingDuration.MINUTES,
        datetime.now(UTC),
        "comments1",
        users["non_admin_user"].id,
    )
    submission_2 = Submission(
        43.6532,
        -79.3832,
        [IssueType.NOT_PROVIDED, IssueType.DAMAGED],
        ParkingDuration.HOURS,
        datetime.now(UTC),
        "comments2",
        users["admin_user"].id,
    )
    submission_3 = Submission(
        43.6532,
        -79.3832,
        [IssueType.NOT_PROVIDED, IssueType.FULL, IssueType.ABANDONDED],
        ParkingDuration.MULTIDAY,
        datetime.now(UTC),
        "comments2",
    )
    submission_4 = Submission(
        43.65,
        -79.40,
        [IssueType.OTHER],
        ParkingDuration.MINUTES,
        datetime.now(UTC),
        "Example of null submitted_datetime",
    )
    db.session.add_all([submission_1, submission_2, submission_3, submission_4])
    db.session.commit()

    # Replicate a grandfathered DB entry with no submitted_datetime
    null_submission = db.session.execute(
        db.select(Submission).filter_by(comments="Example of null submitted_datetime")
    ).scalar_one()
    null_submission.submitted_datetime = None
    db.session.commit()

    return {
        "submission_1": submission_1,
        "submission_2": submission_2,
        "submission_3": submission_3,
        "submission_4": submission_4,
    }


def seed_statuses() -> dict[str, BikeParkingStatus]:
    """Seed the 14 bike parking statuses. Requires an active app context."""
    seeded_statuses = {}
    for (
        code,
        label,
        internal_code,
        description,
        hide_by_default,
    ) in BIKEPARKING_STATUSES:
        if (
            db.session.query(BikeParkingStatus)
            .filter_by(internal_code=internal_code)
            .first()
            is None
        ):
            new_status = BikeParkingStatus(
                code=code,
                label=label,
                internal_code=internal_code,
                description=description,
                hide_by_default=hide_by_default,
            )
            db.session.add(new_status)
            seeded_statuses[internal_code] = new_status
    db.session.commit()
    return seeded_statuses


def seed_status_updates(
    users, submissions, statuses
) -> dict[str, SubmissionStatusUpdate]:
    """Seeds 3 status updates on submission 1. Requires an active app context, users, submissions, and statuses."""

    status_update_1 = SubmissionStatusUpdate(
        submissions=[submissions["submission_1"]],
        user_id=users["admin_user"].id,
        status=statuses["resolved"],
        comments="status update 1",
        effective_datetime=datetime.now(UTC),
    )
    status_update_2 = SubmissionStatusUpdate(
        submissions=[submissions["submission_1"]],
        user_id=users["admin_user"].id,
        status=statuses["app_feedback"],
        comments="status update 2 (flagged)",
        effective_datetime=datetime.now(UTC),
        moderation_status=ModerationStatus.FLAGGED,
    )
    status_update_3 = SubmissionStatusUpdate(
        submissions=[submissions["submission_1"]],
        user_id=users["admin_user"].id,
        status=statuses["archived"],
        comments="status update 3 (blocked)",
        effective_datetime=datetime.now(UTC),
        moderation_status=ModerationStatus.BLOCKED,
    )
    db.session.add_all([status_update_1, status_update_2, status_update_3])
    db.session.commit()

    return {
        "status_update_1": status_update_1,
        "status_update_2": status_update_2,
        "status_update_3": status_update_3,
    }


def seed_comment_updates(users, submissions) -> dict[str, SubmissionComment]:
    """Seeds 4 comment-only updates on submission 1. Requires an active app context, users, submissions, and statuses."""

    comment_update_1 = SubmissionComment(
        submissions=[submissions["submission_1"]],
        user_id=users["admin_user"].id,
        comments="comment update 1",
        effective_datetime=datetime.now(UTC),
    )
    comment_update_2 = SubmissionComment(
        submissions=[submissions["submission_1"]],
        user_id=users["admin_user"].id,
        comments="comment update 2 (private)",
        effective_datetime=datetime.now(UTC),
        visibility=VisibilityStatus.PRIVATE,
    )
    comment_update_3 = SubmissionComment(
        submissions=[submissions["submission_1"]],
        comments="comment update 3 (flagged)",
        effective_datetime=datetime.now(UTC),
        moderation_status=ModerationStatus.FLAGGED,
    )
    comment_update_4 = SubmissionComment(
        submissions=[submissions["submission_1"]],
        comments="comment update 4 (blocked)",
        effective_datetime=datetime.now(UTC),
        moderation_status=ModerationStatus.BLOCKED,
    )
    db.session.add_all(
        [comment_update_1, comment_update_2, comment_update_3, comment_update_4]
    )
    db.session.commit()

    return {
        "comment_update_1": comment_update_1,
        "comment_update_2": comment_update_2,
        "comment_update_3": comment_update_3,
        "comment_update_4": comment_update_4,
    }


def seed_base_data():
    """
    Seeds the following test data:
        - 3 canonical roles
        - 3 test users
        - 4 canonical submissions
        - 14 bike parking statuses
        - 3 submission status updates
        - 4 comment-only updates

    Requires an active app context.
    """
    user_datastore = create_userdatastore(db, User, Role)

    roles = seed_user_roles()
    users = seed_users(user_datastore)
    submissions = seed_submissions(users)

    statuses = seed_statuses()
    status_updates = seed_status_updates(users, submissions, statuses)
    comment_updates = seed_comment_updates(users, submissions)
