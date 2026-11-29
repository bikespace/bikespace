"""Shared seed data used by both manage.py (seed_dev_db) and the pytest session fixture.

Keep this as the source of truth for canonical test/dev submissions and users. Make sure to keep the following files synced to changes in this file:

- bikespace_frontend/e2etests/constants.ts
"""

from datetime import datetime

from flask_security.utils import hash_password

from bikespace_api import create_userdatastore, db
from bikespace_api.admin.admin_models import Role, User
from bikespace_api.admin.roles import ApplicationRoles
from bikespace_api.statuses.statuses_models import (
    BikeParkingStatus,
    StatusName,
    SubmissionComment,
    SubmissionStatusUpdate,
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
    """Seed the two user roles. Requires an active app context."""
    user_role = Role(name=ApplicationRoles.USER)
    super_user_role = Role(name=ApplicationRoles.SUPERUSER)
    for role in [user_role, super_user_role]:
        if db.session.query(Role).filter_by(name=role.name).first() is None:
            db.session.add(role)
            db.session.commit()
    return {
        ApplicationRoles.USER: user_role,
        ApplicationRoles.SUPERUSER: super_user_role,
    }


def seed_users(user_datastore) -> dict[str, User]:
    """Seed the two users. Requires an active app context and user_datastore."""

    instantiated_admin_user = user_datastore.create_user(
        username=admin_user["username"],
        first_name=admin_user["first_name"],
        last_name=admin_user["last_name"],
        email=admin_user["email"],
        password=hash_password(admin_user["password"]),
        roles=[
            Role(name=role_name) for role_name in admin_user["roles"]
        ],  # pragma: no cover
    )
    instantiated_non_admin_user = user_datastore.create_user(
        username=non_admin_user["username"],
        first_name=non_admin_user["first_name"],
        last_name=non_admin_user["last_name"],
        email=non_admin_user["email"],
        password=hash_password(non_admin_user["password"]),
        roles=[
            Role(name=role_name) for role_name in non_admin_user["roles"]
        ],  # pragma: no cover
    )
    db.session.commit()

    return {
        "admin_user": instantiated_admin_user,
        "non_admin_user": instantiated_non_admin_user,
    }


def seed_submissions(users) -> dict[str, Submission]:
    """Seed the four submissions. Requires an active app context and users."""
    submission_1 = Submission(
        43.6532,
        -79.3832,
        [IssueType.ABANDONDED],
        ParkingDuration.MINUTES,
        datetime.now(),
        "comments1",
        users["non_admin_user"].id,
    )
    submission_2 = Submission(
        43.6532,
        -79.3832,
        [IssueType.NOT_PROVIDED, IssueType.DAMAGED],
        ParkingDuration.HOURS,
        datetime.now(),
        "comments2",
        users["admin_user"].id,
    )
    submission_3 = Submission(
        43.6532,
        -79.3832,
        [IssueType.NOT_PROVIDED, IssueType.FULL, IssueType.ABANDONDED],
        ParkingDuration.MULTIDAY,
        datetime.now(),
        "comments2",
    )
    submission_4 = Submission(
        43.65,
        -79.40,
        [IssueType.OTHER],
        ParkingDuration.MINUTES,
        datetime.now(),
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
    """Seeds ? status updates. Requires an active app context, users, submissions, and statuses."""

    status_update_1 = SubmissionStatusUpdate(
        submissions=[submissions["submission_1"]],
        user_id=users["admin_user"].id,
        status_id=statuses["resolved"].id,
        status=statuses["resolved"],
        comments="status update 1",
        effective_datetime=datetime.now(),
    )
    db.session.add_all([status_update_1])
    db.session.commit()

    return {
        "status_update_1": status_update_1,
    }


def seed_comment_updates(users, submissions) -> dict[str, SubmissionComment]:
    """Seeds ? comment-only updates. Requires an active app context, users, submissions, and statuses."""

    comment_update_1 = SubmissionComment(
        submissions=[submissions["submission_1"]],
        user_id=users["admin_user"].id,
        comments="comment update 1",
        effective_datetime=datetime.now(),
    )
    db.session.add_all([comment_update_1])
    db.session.commit()

    return {
        "comment_update_1": comment_update_1,
    }


def seed_base_data():
    """
    Seeds the following test data:
        - 2 canonical roles
        - 2 test users
        - 4 canonical submissions
        - 14 bike parking statuses
        - ? submission status updates

    Requires an active app context.
    """
    # TODO add to description that it also seeds statuse and comment updates
    user_datastore = create_userdatastore(db, User, Role)

    roles = seed_user_roles()
    users = seed_users(user_datastore)
    submissions = seed_submissions(users)

    statuses = seed_statuses()
    status_updates = seed_status_updates(users, submissions, statuses)
    comment_updates = seed_comment_updates(users, submissions)
