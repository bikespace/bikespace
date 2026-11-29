from datetime import timedelta

import pytest
from sqlalchemy import text

from bikespace_api import db
from bikespace_api.admin.admin_models import Role, User
from bikespace_api.admin.roles import ApplicationRoles
from bikespace_api.seed import SEED_USERS, seed_base_data, seed_statuses
from bikespace_api.statuses.statuses_models import (
    BikeParkingStatus,
    SubmissionComment,
    SubmissionStatusUpdate,
)
from bikespace_api.submissions.submissions_models import Submission


@pytest.mark.uses_db
def test_seed_base_data_skips_existing_roles(flask_app):
    """The role guard (line 71) takes the False branch when roles already exist."""
    with flask_app.app_context():
        meta = db.metadata
        table_names = ", ".join(f'"{t.name}"' for t in meta.sorted_tables)
        db.session.execute(
            text(f"TRUNCATE TABLE {table_names} RESTART IDENTITY CASCADE")
        )
        db.session.commit()

        db.session.add(Role(name=ApplicationRoles.USER))
        db.session.add(Role(name=ApplicationRoles.EDITOR))
        db.session.add(Role(name=ApplicationRoles.SUPERUSER))
        db.session.commit()

        seed_base_data()

        roles = db.session.query(Role).all()
        assert {r.name for r in roles} == {  # pragma: no branch
            ApplicationRoles.USER,
            ApplicationRoles.EDITOR,
            ApplicationRoles.SUPERUSER,
        }


@pytest.mark.uses_db
def test_seed_statuses_skips_existing(flask_app):
    """The status guard takes the False branch when statuses already exist."""
    with flask_app.app_context():
        meta = db.metadata
        table_names = ", ".join(f'"{t.name}"' for t in meta.sorted_tables)
        db.session.execute(
            text(f"TRUNCATE TABLE {table_names} RESTART IDENTITY CASCADE")
        )
        db.session.commit()

        seed_statuses()
        seed_statuses()

        count = db.session.query(BikeParkingStatus).count()
        assert count == 14

        new_report_count = (
            db.session.query(BikeParkingStatus)
            .filter_by(internal_code="new_report")
            .count()
        )
        assert new_report_count == 1


@pytest.mark.uses_db
@pytest.mark.parametrize("user_key", list(SEED_USERS))
def test_seed_users_have_expected_roles(flask_app, clean_db, user_key):
    """
    GIVEN the seeded admin, non-admin, and editor users
    WHEN each user is loaded from the database
    THEN the user exists with exactly the roles listed in SEED_USERS
    """
    expected = SEED_USERS[user_key]
    with flask_app.app_context():
        user = User.query.filter_by(email=expected["email"]).one()
        assert user.username == expected["username"]
        assert {r.name for r in user.roles} == set(
            expected["roles"]
        )  # pragma: no cover


@pytest.mark.uses_db
def test_seed_datetimes_are_utc(flask_app, clean_db):
    """
    GIVEN the seeded submissions, status updates, and comments
    WHEN their datetimes are loaded from the database
    THEN they match the database's current time rather than being offset by the machine's local UTC offset (e.g. a naive local datetime would be stored hours early or, east of UTC, in the future, leaving the seeded status update not yet in effect)
    """
    with flask_app.app_context():
        now = db.session.scalar(db.select(db.func.now()))
        parking_times = db.session.scalars(db.select(Submission.parking_time)).all()
        effective_datetimes = db.session.scalars(
            db.select(SubmissionStatusUpdate.effective_datetime).union_all(
                db.select(SubmissionComment.effective_datetime)
            )
        ).all()

        assert len(parking_times) == 4
        assert len(effective_datetimes) == 2
        for dt in [*parking_times, *effective_datetimes]:
            assert dt <= now
            assert now - dt < timedelta(minutes=5)
