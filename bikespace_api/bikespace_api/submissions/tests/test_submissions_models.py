from datetime import datetime, timedelta, timezone

import pytest
from bikespace_api.admin.admin_models import User
from bikespace_api.seed import admin_user
from bikespace_api.statuses.statuses_models import (
    BikeParkingStatus,
    ModerationStatus,
    SubmissionStatusUpdate,
)
from bikespace_api.submissions.submissions_models import (
    IssueType,
    ParkingDuration,
    Submission,
)

from bikespace_api import db  # type: ignore


def test_enum_string_methods():
    """
    GIVEN the IssueType or ParkingDuration enum
    WHEN __str__ is called
    The enum's name property is returned
    """
    assert str(IssueType.NOT_PROVIDED) == IssueType.NOT_PROVIDED.name
    assert str(ParkingDuration.MINUTES) == ParkingDuration.MINUTES.name


def test_new_submission_without_user(new_submission_without_user):
    """
    GIVEN a Submission model without a user
    WHEN a new submission is created
    THEN check the properties are defined correctly
    """
    datetime_string = "2023-08-19 15:17:17.234235"
    datetime_object = datetime.strptime(datetime_string, "%Y-%m-%d %H:%M:%S.%f")
    current_datetime = datetime.now(timezone.utc)
    assert new_submission_without_user.latitude == 43.6532
    assert new_submission_without_user.longitude == -79.3832
    assert new_submission_without_user.issues == [IssueType.ABANDONDED]
    assert new_submission_without_user.parking_duration == ParkingDuration.MINUTES
    assert new_submission_without_user.parking_time == datetime_object
    assert new_submission_without_user.comments == "comments"
    assert (
        current_datetime - new_submission_without_user.submitted_datetime
    ).total_seconds() < 1
    assert new_submission_without_user.user_id is None


def test_new_submission_with_user(new_submission_with_user, new_base_user):
    """
    GIVEN a Submission model with new_base_user
    WHEN a new Submission is created
    THEN check that the properties are defined correctly
    """
    datetime_string = "2026-01-02 15:17:17.234235"
    datetime_object = datetime.strptime(datetime_string, "%Y-%m-%d %H:%M:%S.%f")
    current_datetime = datetime.now(timezone.utc)
    assert new_submission_with_user.latitude == 43.7532
    assert new_submission_with_user.longitude == -79.4832
    assert new_submission_with_user.issues == [IssueType.ABANDONDED]
    assert new_submission_with_user.parking_duration == ParkingDuration.MINUTES
    assert new_submission_with_user.parking_time == datetime_object
    assert new_submission_with_user.comments == "comments submission with user"
    assert (
        current_datetime - new_submission_with_user.submitted_datetime
    ).total_seconds() < 1
    assert new_submission_with_user.user_id == new_base_user.id


# CURRENT STATUS LOGIC
# --------------------

NOW = datetime.now(timezone.utc)
PAST = NOW - timedelta(days=2)
RECENT_PAST = NOW - timedelta(days=1)
FUTURE = NOW + timedelta(days=1)


def _make_submission(comments: str = "current status test") -> int:
    """Create a submission with no status updates and return its id. Requires an active app context."""
    submission = Submission(
        43.65,
        -79.38,
        [IssueType.FULL],
        ParkingDuration.MINUTES,
        NOW,
        comments,
    )
    db.session.add(submission)
    db.session.commit()
    return submission.id


def _add_status_update(
    submission_ids: list[int],
    internal_code: str,
    effective_datetime: datetime,
    moderation_status: ModerationStatus | None = None,
) -> int:
    """Create a status update by the seeded admin user linked to the given submissions and return its id. Requires an active app context."""
    admin = db.session.scalars(
        db.select(User).filter_by(email=admin_user["email"])
    ).one()
    status = db.session.scalars(
        db.select(BikeParkingStatus).filter_by(internal_code=internal_code)
    ).one()
    submissions = db.session.scalars(
        db.select(Submission).where(Submission.id.in_(submission_ids))
    ).all()
    update = SubmissionStatusUpdate(
        submissions=submissions,
        user_id=admin.id,
        status=status,
        effective_datetime=effective_datetime,
        moderation_status=moderation_status,
    )
    db.session.add(update)
    db.session.commit()
    return update.id


def _load_submission(submission_id: int) -> Submission:
    """Load a submission fresh from the database so that the current_status_update relationship is re-queried rather than served from the identity map."""
    db.session.expunge_all()
    return db.session.scalars(
        db.select(Submission).where(Submission.id == submission_id)
    ).one()


@pytest.mark.uses_db
class TestSubmissionCurrentStatus:
    """Tests for Submission.current_status_update and Submission.status"""

    def test_latest_past_update_wins(self, flask_app, clean_db):
        """
        GIVEN a submission with two past status updates, where the more recent one was created first (and so has the lower id)
        WHEN the submission's current status is loaded
        THEN the update with the latest effective_datetime is used, regardless of id order
        """
        with flask_app.app_context():
            submission_id = _make_submission()
            latest_id = _add_status_update([submission_id], "resolved", RECENT_PAST)
            older_id = _add_status_update([submission_id], "new_report", PAST)
            assert older_id > latest_id

            submission = _load_submission(submission_id)
            assert submission.current_status_update.id == latest_id
            assert submission.status.internal_code == "resolved"

    def test_future_update_ignored(self, flask_app, clean_db):
        """
        GIVEN a submission with a past status update and a newer future-dated status update
        WHEN the submission's current status is loaded
        THEN the future-dated update is ignored and the past update is used
        """
        with flask_app.app_context():
            submission_id = _make_submission()
            past_id = _add_status_update([submission_id], "new_report", PAST)
            _add_status_update([submission_id], "resolved", FUTURE)

            submission = _load_submission(submission_id)
            assert submission.current_status_update.id == past_id
            assert submission.status.internal_code == "new_report"

    def test_only_future_updates(self, flask_app, clean_db):
        """
        GIVEN a submission whose only status update is future-dated
        WHEN the submission's current status is loaded
        THEN there is no current status
        """
        with flask_app.app_context():
            submission_id = _make_submission()
            _add_status_update([submission_id], "resolved", FUTURE)

            submission = _load_submission(submission_id)
            assert submission.current_status_update is None
            assert submission.status is None

    @pytest.mark.parametrize("moderation_status", list(ModerationStatus))
    def test_moderated_update_ignored(self, flask_app, clean_db, moderation_status):
        """
        GIVEN a submission with a past status update and a newer status update that is flagged or blocked for moderation
        WHEN the submission's current status is loaded
        THEN the moderated update is ignored and the older unmoderated update is used
        """
        with flask_app.app_context():
            submission_id = _make_submission()
            visible_id = _add_status_update([submission_id], "new_report", PAST)
            _add_status_update(
                [submission_id], "resolved", RECENT_PAST, moderation_status
            )

            submission = _load_submission(submission_id)
            assert submission.current_status_update.id == visible_id
            assert submission.status.internal_code == "new_report"

    @pytest.mark.parametrize("moderation_status", list(ModerationStatus))
    def test_only_moderated_updates(self, flask_app, clean_db, moderation_status):
        """
        GIVEN a submission whose only status update is flagged or blocked for moderation
        WHEN the submission's current status is loaded
        THEN there is no current status
        """
        with flask_app.app_context():
            submission_id = _make_submission()
            _add_status_update([submission_id], "resolved", PAST, moderation_status)

            submission = _load_submission(submission_id)
            assert submission.status is None

    def test_same_effective_datetime_highest_id_wins(self, flask_app, clean_db):
        """
        GIVEN a submission with two status updates that have the same effective_datetime
        WHEN the submission's current status is loaded
        THEN the update with the highest id (i.e. created last) is used as a tie-breaker
        """
        with flask_app.app_context():
            submission_id = _make_submission()
            first_id = _add_status_update([submission_id], "resolved", PAST)
            second_id = _add_status_update([submission_id], "new_report", PAST)
            assert second_id > first_id

            submission = _load_submission(submission_id)
            assert submission.current_status_update.id == second_id
            assert submission.status.internal_code == "new_report"

    def test_no_updates(self, flask_app, clean_db):
        """
        GIVEN a submission with no status updates
        WHEN the submission's current status is loaded
        THEN there is no current status
        """
        with flask_app.app_context():
            submission_id = _make_submission()

            submission = _load_submission(submission_id)
            assert submission.current_status_update is None
            assert submission.status is None

    def test_shared_update_applies_to_each_submission(self, flask_app, clean_db):
        """
        GIVEN one status update linked to several submissions
        WHEN each submission's current status is loaded, individually and together in one query
        THEN every submission shows that status update
        """
        with flask_app.app_context():
            submission_ids = [
                _make_submission(f"shared {i}") for i in range(3)
            ]  # pragma: no cover
            update_id = _add_status_update(submission_ids, "reported_to_city", PAST)

            for submission_id in submission_ids:
                submission = _load_submission(submission_id)
                assert submission.current_status_update.id == update_id
                assert submission.status.internal_code == "reported_to_city"

            db.session.expunge_all()
            submissions = db.session.scalars(
                db.select(Submission).where(Submission.id.in_(submission_ids))
            ).all()
            assert len(submissions) == 3
            assert {s.current_status_update.id for s in submissions} == {
                update_id
            }  # pragma: no cover

    def test_current_status_partitioned_by_submission(self, flask_app, clean_db):
        """
        GIVEN two submissions sharing an older status update, where only one of them also has a newer status update
        WHEN both submissions are loaded in a single query
        THEN each submission gets its own latest status, i.e. the newer update does not leak to the other submission
        """
        with flask_app.app_context():
            shared_only_id = _make_submission("shared only")
            with_newer_id = _make_submission("with newer")
            shared_update_id = _add_status_update(
                [shared_only_id, with_newer_id], "new_report", PAST
            )
            newer_update_id = _add_status_update(
                [with_newer_id], "resolved", RECENT_PAST
            )

            db.session.expunge_all()
            submissions = {  # pragma: no cover
                s.id: s
                for s in db.session.scalars(
                    db.select(Submission).where(
                        Submission.id.in_([shared_only_id, with_newer_id])
                    )
                )
            }
            assert submissions[shared_only_id].current_status_update.id == (
                shared_update_id
            )
            assert submissions[with_newer_id].current_status_update.id == (
                newer_update_id
            )
