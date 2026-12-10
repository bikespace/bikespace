from datetime import datetime, UTC, timedelta

import pytest
from sqlalchemy.exc import IntegrityError
from bikespace_api.admin.admin_models import User
from bikespace_api.seed import admin_user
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

from bikespace_api import db  # type: ignore


def _get_admin() -> User:
    return db.session.scalars(
        db.select(User).filter_by(email=admin_user["email"])
    ).one()


def _get_status(internal_code: str) -> BikeParkingStatus:
    return db.session.scalars(
        db.select(BikeParkingStatus).filter_by(internal_code=internal_code)
    ).one()


def _make_submissions(n: int) -> list[Submission]:
    submissions = [
        Submission(
            43.65,
            -79.38,
            [IssueType.FULL],
            ParkingDuration.MINUTES,
            datetime.now(UTC),
            f"status model test {i}",
        )
        for i in range(n)
    ]
    db.session.add_all(submissions)
    db.session.commit()
    return submissions


def test_status_name_enum_string_methods():
    """
    GIVEN the StatusName enum
    WHEN __str__ is called
    THEN the enum's name property is returned
    """
    for member in StatusName:
        assert str(member) == member.name


def test_new_bikeparking_status_defaults():
    """
    GIVEN a BikeParkingStatus model
    WHEN a new status is created with only required fields
    THEN hide_by_default is False and timestamps are set to approximately now
    """
    before = datetime.now(UTC)
    status = BikeParkingStatus(
        code=StatusName.ACTION_REQUIRED,
        internal_code="new_report",
        description="Issue has been reported but no action taken yet",
    )
    after = datetime.now(UTC)

    assert status.code == StatusName.ACTION_REQUIRED
    assert status.internal_code == "new_report"
    assert status.description == "Issue has been reported but no action taken yet"
    assert status.hide_by_default is False
    assert before <= status.created_at <= after
    assert before <= status.updated_at <= after


def test_new_bikeparking_status_hide_by_default_true():
    """
    GIVEN a BikeParkingStatus model
    WHEN hide_by_default is set to True
    THEN the field is stored correctly
    """
    status = BikeParkingStatus(
        code=StatusName.CLOSED_UNRESOLVED,
        internal_code="archived",
        description="Issue closed; no recent action taken",
        hide_by_default=True,
    )
    assert status.hide_by_default is True


def test_all_status_name_enum_values():
    """
    GIVEN the StatusName enum
    WHEN all values are checked
    THEN all six expected values are present
    """
    expected_values = {
        "action_required",
        "resolution_pending",
        "resolved_success",
        "resolved_informational",
        "closed_unresolved",
        "invalid_submission",
    }
    assert {m.value for m in StatusName} == expected_values


@pytest.mark.parametrize("enum_class", [ModerationStatus, VisibilityStatus])
def test_update_enum_string_methods(enum_class):
    """
    GIVEN the ModerationStatus or VisibilityStatus enum
    WHEN __str__ is called on each member
    THEN the enum's name property is returned
    """
    for member in enum_class:
        assert str(member) == member.name


@pytest.mark.uses_db
class TestSubmissionUpdateModels:
    """Tests for the SubmissionStatusUpdate and SubmissionComment models"""

    def test_status_update_defaults(self, flask_app, clean_db):
        """
        GIVEN a SubmissionStatusUpdate created without effective_datetime, comments, or moderation_status
        WHEN it is saved to the database
        THEN effective_datetime and submitted_datetime default to approximately now and the optional fields are None
        """
        with flask_app.app_context():
            (submission,) = _make_submissions(1)
            before = datetime.now(UTC)
            update = SubmissionStatusUpdate(
                submissions=[submission],
                user_id=_get_admin().id,
                status=_get_status("new_report"),
            )
            db.session.add(update)
            db.session.commit()
            after = datetime.now(UTC)

            assert before <= update.effective_datetime <= after
            assert before <= update.submitted_datetime <= after
            assert update.comments is None
            assert update.moderation_status is None

    def test_comment_defaults(self, flask_app, clean_db):
        """
        GIVEN a SubmissionComment created with only submissions and comments
        WHEN it is saved to the database
        THEN the datetimes default to approximately now, visibility defaults to PUBLIC, and the user is None
        """
        with flask_app.app_context():
            (submission,) = _make_submissions(1)
            before = datetime.now(UTC)
            comment = SubmissionComment(
                submissions=[submission], comments="default test"
            )
            db.session.add(comment)
            db.session.commit()
            after = datetime.now(UTC)

            assert before <= comment.effective_datetime <= after
            assert before <= comment.submitted_datetime <= after
            assert comment.visibility == VisibilityStatus.PUBLIC
            assert comment.moderation_status is None
            assert comment.user_id is None
            assert comment.user is None

    def test_submission_ids(self, flask_app, clean_db):
        """
        GIVEN a SubmissionStatusUpdate and a SubmissionComment each linked to several submissions
        WHEN the submission_ids property is read
        THEN the ids of all linked submissions are returned
        """
        with flask_app.app_context():
            submissions = _make_submissions(3)
            expected_ids = {s.id for s in submissions}
            update = SubmissionStatusUpdate(
                submissions=submissions,
                user_id=_get_admin().id,
                status=_get_status("new_report"),
            )
            comment = SubmissionComment(submissions=submissions, comments="multi")
            db.session.add_all([update, comment])
            db.session.commit()

            assert set(update.submission_ids) == expected_ids
            assert len(update.submission_ids) == 3
            assert set(comment.submission_ids) == expected_ids
            assert len(comment.submission_ids) == 3

    def test_submission_ids_empty(self):
        """
        GIVEN a SubmissionStatusUpdate and a SubmissionComment with no linked submissions
        WHEN the submission_ids property is read
        THEN an empty list is returned
        """
        assert SubmissionStatusUpdate().submission_ids == []
        assert SubmissionComment().submission_ids == []

    def test_user_relationships(self, flask_app, clean_db):
        """
        GIVEN a SubmissionStatusUpdate and a SubmissionComment created by the admin user
        WHEN the user relationships are read in both directions
        THEN each update's user is the admin, and the admin's update lists include both updates
        """
        with flask_app.app_context():
            (submission,) = _make_submissions(1)
            admin = _get_admin()
            update = SubmissionStatusUpdate(
                submissions=[submission],
                user_id=admin.id,
                status=_get_status("new_report"),
            )
            comment = SubmissionComment(
                submissions=[submission], user_id=admin.id, comments="by admin"
            )
            db.session.add_all([update, comment])
            db.session.commit()
            update_id, comment_id = update.id, comment.id
            db.session.expunge_all()

            update = db.session.get(SubmissionStatusUpdate, update_id)
            comment = db.session.get(SubmissionComment, comment_id)
            assert update.user.email == admin_user["email"]
            assert comment.user.email == admin_user["email"]

            admin = _get_admin()
            assert update_id in {u.id for u in admin.submission_status_updates}
            assert comment_id in {c.id for c in admin.submission_comment_updates}

    def test_submission_back_populates(self, flask_app, clean_db):
        """
        GIVEN a SubmissionStatusUpdate and a SubmissionComment linked to a submission
        WHEN the submission's status_updates and comment_updates are read
        THEN each list contains the linked update
        """
        with flask_app.app_context():
            (submission,) = _make_submissions(1)
            update = SubmissionStatusUpdate(
                submissions=[submission],
                user_id=_get_admin().id,
                status=_get_status("new_report"),
            )
            comment = SubmissionComment(submissions=[submission], comments="linked")
            db.session.add_all([update, comment])
            db.session.commit()

            assert submission.status_updates == [update]
            assert submission.comment_updates == [comment]
            assert update.status.status_updates[-1] is update

    def test_future_effective_datetime_rejected_status_update(
        self, flask_app, clean_db
    ):
        """
        GIVEN a SubmissionStatusUpdate created with an effective_datetime in the future
        WHEN it is saved to the database
        THEN an IntegrityError and the CheckConstraint name is thrown
        """
        with (
            flask_app.app_context(),
            pytest.raises(IntegrityError, match=r".*no_future_effective_datetimes.*"),
        ):
            (submission,) = _make_submissions(1)
            update = SubmissionStatusUpdate(
                submissions=[submission],
                effective_datetime=datetime.now(UTC) + timedelta(days=1),
                user_id=_get_admin().id,
                status=_get_status("new_report"),
            )
            db.session.add(update)
            db.session.commit()

    def test_future_effective_datetime_rejected_comment(self, flask_app, clean_db):
        """
        GIVEN a SubmissionComment created with an effective_datetime in the future
        WHEN it is saved to the database
        THEN an IntegrityError and the CheckConstraint name is thrown
        """
        with (
            flask_app.app_context(),
            pytest.raises(IntegrityError, match=r".*no_future_effective_datetimes.*"),
        ):
            (submission,) = _make_submissions(1)
            comment = SubmissionComment(
                submissions=[submission],
                comments="default test",
                effective_datetime=datetime.now(UTC) + timedelta(days=1),
            )
            db.session.add(comment)
            db.session.commit()
