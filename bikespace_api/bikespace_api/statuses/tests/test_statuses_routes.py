import json
import re
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from unittest.mock import patch

import pytest
from bikespace_api.admin.admin_models import User
from bikespace_api.seed import admin_user, non_admin_user
from bikespace_api.statuses.statuses_models import (
    BikeParkingStatus,
    StatusName,
    StatusUpdateToSubmission,
    SubmissionComment,
    SubmissionStatusUpdate,
    VisibilityStatus,
)
from bikespace_api.statuses.statuses_routes import get_submissions_or_404
from bikespace_api.submissions.submissions_models import Submission
from sqlalchemy.exc import IntegrityError as SaIntegrityError
from werkzeug.exceptions import NotFound

from bikespace_api import db

VISIBLE_STATUS = {
    "code": StatusName.ACTION_REQUIRED,
    "label": "Test visible",
    "internal_code": "test_visible",
    "description": "Test visible status",
    "hide_by_default": False,
}

HIDDEN_STATUS = {
    "code": StatusName.CLOSED_UNRESOLVED,
    "label": "Test hidden",
    "internal_code": "test_hidden",
    "description": "Test hidden status",
    "hide_by_default": True,
}


class TestGetBikeParkingStatuses:
    """Tests for GET /api/v2/submissions/bikeparking-statuses"""

    def test_get_statuses_returns_200(self, test_client):
        """
        GIVEN a Flask application configured for testing
        WHEN GET '/api/v2/submissions/bikeparking-statuses' is requested
        THEN check that the response is 200 with a JSON list
        """
        response = test_client.get("/api/v2/submissions/bikeparking-statuses")
        assert response.status_code == HTTPStatus.OK
        assert response.headers["Content-Type"] == "application/json"
        assert isinstance(response.json, list)

    def test_get_statuses_returns_all_including_hidden(
        self, flask_app, test_client, clean_db
    ):
        """
        GIVEN a Flask application with one visible and one hidden status
        WHEN GET '/api/v2/submissions/bikeparking-statuses' is requested
        THEN both visible and hidden statuses are returned
        """
        with flask_app.app_context():
            db.session.add(BikeParkingStatus(**VISIBLE_STATUS))
            db.session.add(BikeParkingStatus(**HIDDEN_STATUS))
            db.session.commit()

        response = test_client.get("/api/v2/submissions/bikeparking-statuses")
        assert response.status_code == HTTPStatus.OK
        returned_names = [s["internal_code"] for s in response.json]
        assert VISIBLE_STATUS["internal_code"] in returned_names
        assert HIDDEN_STATUS["internal_code"] in returned_names

    def test_get_statuses_response_shape(self, flask_app, test_client, clean_db):
        """
        GIVEN a Flask application with a seeded status
        WHEN GET '/api/v2/submissions/bikeparking-statuses' is requested
        THEN each item has the expected fields with correct types
        """
        with flask_app.app_context():
            db.session.add(BikeParkingStatus(**VISIBLE_STATUS))
            db.session.commit()

        response = test_client.get("/api/v2/submissions/bikeparking-statuses")
        assert response.status_code == HTTPStatus.OK
        assert len(response.json) > 0

        item = response.json[0]
        assert all(
            k in item
            for k in (
                "id",
                "code",
                "label",
                "internal_code",
                "description",
                "hide_by_default",
                "created_at",
                "updated_at",
            )
        )
        assert isinstance(item["id"], int)
        assert isinstance(item["code"], str)
        assert isinstance(item["label"], str)
        assert isinstance(item["internal_code"], str)
        assert isinstance(item["description"], str)
        assert isinstance(item["hide_by_default"], bool)

    def test_get_statuses_empty_db(self, flask_app, test_client, clean_db):
        """
        GIVEN a Flask application with no statuses in the database
        WHEN GET '/api/v2/submissions/bikeparking-statuses' is requested
        THEN an empty list is returned
        """
        with flask_app.app_context():
            # seeded status updates reference the statuses, so remove them first
            # (deleted individually since sqlalchemy-continuum can't version bulk deletes)
            for model in (SubmissionStatusUpdate, BikeParkingStatus):
                for obj in db.session.scalars(db.select(model)).unique():
                    db.session.delete(obj)
                db.session.flush()
            db.session.commit()

        response = test_client.get("/api/v2/submissions/bikeparking-statuses")
        assert response.status_code == HTTPStatus.OK
        assert response.json == []

    def test_get_statuses_seed_data_loaded(self, flask_app, test_client, clean_db):
        """
        GIVEN a Flask application with seed data loaded
        WHEN GET '/api/v2/submissions/bikeparking-statuses' is requested
        THEN all 14 seeded statuses are present
        """
        response = test_client.get("/api/v2/submissions/bikeparking-statuses")
        assert response.status_code == HTTPStatus.OK
        assert len(response.json) == 14

    def test_get_statuses_versioning(self, flask_app, test_client, clean_db):
        """
        GIVEN a BikeParkingStatus that is created then updated
        WHEN the status is modified
        THEN the change is tracked in the version history table via sqlalchemy_continuum
        """
        from sqlalchemy_continuum import version_class

        with flask_app.app_context():
            status = BikeParkingStatus(**VISIBLE_STATUS)
            db.session.add(status)
            db.session.commit()
            status_id = status.id

            status.description = "Updated description"
            db.session.commit()

            BikeParkingStatusVersion = version_class(BikeParkingStatus)
            versions = (
                BikeParkingStatusVersion.query.filter_by(id=status_id)
                .order_by(BikeParkingStatusVersion.transaction_id)
                .all()
            )

        assert len(versions) == 2
        assert versions[0].description == VISIBLE_STATUS["description"]
        assert versions[1].description == "Updated description"


STATUS_UPDATES_URL = "/api/v2/submissions/status-updates"
COMMENTS_URL = "/api/v2/submissions/comments"

# seeded submissions 2-4 have no status updates (see seed.py)
UNUPDATED_SUBMISSION_ID = 2


@pytest.fixture()
def status_update_payload():
    return {
        "submission_ids": [UNUPDATED_SUBMISSION_ID],
        "status_internal_code": "reported_to_city",
        "comments": "Reported via 311",
        "effective_datetime": "2024-01-01T12:00:00+00:00",
    }


@pytest.fixture()
def comment_payload():
    return {
        "submission_ids": [UNUPDATED_SUBMISSION_ID],
        "comments": "This rack is still broken",
        "visibility": "public",
        "effective_datetime": "2024-01-01T12:00:00+00:00",
    }


def _get_user_id(email: str) -> int:
    return db.session.scalars(db.select(User.id).filter_by(email=email)).one()


class TestGetSubmissionsOr404:
    """Tests for the get_submissions_or_404 helper"""

    @pytest.mark.uses_db
    def test_returns_existing_submissions(self, flask_app, clean_db):
        """
        GIVEN a list of existing submission ids that contains a duplicate
        WHEN get_submissions_or_404 is called
        THEN each matching Submission is returned once
        """
        with flask_app.app_context():
            submissions = get_submissions_or_404([1, 2, 2])
            assert sorted(s.id for s in submissions) == [1, 2]
            assert all(isinstance(s, Submission) for s in submissions)

    @pytest.mark.uses_db
    def test_aborts_for_missing_submissions(self, flask_app, clean_db):
        """
        GIVEN a list of submission ids where some do not exist
        WHEN get_submissions_or_404 is called
        THEN a 404 is raised listing only the missing ids in sorted order
        """
        with flask_app.app_context():
            with pytest.raises(NotFound) as exc_info:
                get_submissions_or_404([99999, 1, 99998])
        assert exc_info.value.code == HTTPStatus.NOT_FOUND
        assert exc_info.value.data["message"] == (
            "Could not find submissions 99998, 99999"
        )


class TestPostSubmissionStatusUpdate:
    """Tests for POST /api/v2/submissions/status-updates"""

    @pytest.mark.uses_db
    def test_post_status_update(
        self, flask_app, test_client, token_auth_headers_admin, status_update_payload
    ):
        """
        GIVEN an authenticated admin user
        WHEN a valid status update is posted (with profanity in the comments)
        THEN the response is 201 and the update is saved with the admin as user, the requested status, the linked submission, and censored comments
        """
        status_update_payload["comments"] = "this rack is shit"
        response = test_client.post(
            STATUS_UPDATES_URL,
            json=status_update_payload,
            headers=token_auth_headers_admin,
        )
        assert response.status_code == HTTPStatus.CREATED
        assert response.json["status"] == "created"
        assert (
            response.json["submission_ids"] == status_update_payload["submission_ids"]
        )
        update_id = response.json["submission_status_update_id"]

        with flask_app.app_context():
            update = db.session.get(SubmissionStatusUpdate, update_id)
            assert update.user_id == _get_user_id(admin_user["email"])
            assert update.user.username == admin_user["username"]
            assert update.status.internal_code == "reported_to_city"
            assert update.submission_ids == [UNUPDATED_SUBMISSION_ID]
            assert update.comments == "this rack is ****"
            assert (
                update.effective_datetime.isoformat()
                == (status_update_payload["effective_datetime"])
            )
            assert update.moderation_status is None

    @pytest.mark.uses_db
    def test_post_status_update_multiple_submissions(
        self, flask_app, test_client, token_auth_headers_admin, status_update_payload
    ):
        """
        GIVEN an authenticated admin user
        WHEN a status update is posted for several submissions, with one id repeated
        THEN the update is linked exactly once to each submission
        """
        status_update_payload["submission_ids"] = [2, 3, 3, 4]
        response = test_client.post(
            STATUS_UPDATES_URL,
            json=status_update_payload,
            headers=token_auth_headers_admin,
        )
        assert response.status_code == HTTPStatus.CREATED
        assert (
            response.json["submission_ids"] == status_update_payload["submission_ids"]
        )
        update_id = response.json["submission_status_update_id"]

        with flask_app.app_context():
            update = db.session.get(SubmissionStatusUpdate, update_id)
            assert sorted(update.submission_ids) == [2, 3, 4]
            link_count = db.session.scalar(
                db.select(db.func.count())
                .select_from(StatusUpdateToSubmission)
                .where(StatusUpdateToSubmission.c.status_update_id == update_id)
            )
            assert link_count == 3

    @pytest.mark.uses_db
    def test_post_status_update_without_comments(
        self, flask_app, test_client, token_auth_headers_admin, status_update_payload
    ):
        """
        GIVEN an authenticated admin user
        WHEN a status update is posted without comments
        THEN the update is saved with comments set to None
        """
        del status_update_payload["comments"]
        response = test_client.post(
            STATUS_UPDATES_URL,
            json=status_update_payload,
            headers=token_auth_headers_admin,
        )
        assert response.status_code == HTTPStatus.CREATED

        with flask_app.app_context():
            update = db.session.get(
                SubmissionStatusUpdate, response.json["submission_status_update_id"]
            )
            assert update.comments is None

    @pytest.mark.uses_db
    def test_post_status_update_as_editor(
        self, test_client, token_auth_headers_editor, status_update_payload
    ):
        """
        GIVEN an authenticated user with the EDITOR role but not the SUPERUSER role
        WHEN a valid status update is posted
        THEN the response is 201
        """
        response = test_client.post(
            STATUS_UPDATES_URL,
            json=status_update_payload,
            headers=token_auth_headers_editor,
        )
        assert response.status_code == HTTPStatus.CREATED

    @pytest.mark.uses_db
    def test_post_status_update_wrong_role(
        self,
        flask_app,
        test_client,
        token_auth_headers_regular_user,
        status_update_payload,
    ):
        """
        GIVEN an authenticated user without the SUPERUSER or EDITOR role
        WHEN a status update is posted
        THEN the response is 403 and nothing is saved
        """
        response = test_client.post(
            STATUS_UPDATES_URL,
            json=status_update_payload,
            headers=token_auth_headers_regular_user,
        )
        assert response.status_code == HTTPStatus.FORBIDDEN
        with flask_app.app_context():
            assert (
                db.session.get(Submission, UNUPDATED_SUBMISSION_ID).status_updates == []
            )

    @pytest.mark.uses_db
    def test_post_status_update_without_auth(
        self, flask_app, test_client, clean_db, status_update_payload
    ):
        """
        GIVEN no authenticated user
        WHEN a status update is posted
        THEN the response is 401 and nothing is saved
        """
        response = test_client.post(
            STATUS_UPDATES_URL,
            json=status_update_payload,
            headers={"Accept": "application/json"},
        )
        assert response.status_code == HTTPStatus.UNAUTHORIZED
        with flask_app.app_context():
            assert (
                db.session.get(Submission, UNUPDATED_SUBMISSION_ID).status_updates == []
            )

    @pytest.mark.uses_db
    def test_post_status_update_missing_submissions(
        self, test_client, token_auth_headers_admin, status_update_payload
    ):
        """
        GIVEN an authenticated admin user
        WHEN a status update is posted referencing submissions that do not exist
        THEN the response is 404 with a message listing the missing ids
        """
        status_update_payload["submission_ids"] = [99999, 2, 99998]
        response = test_client.post(
            STATUS_UPDATES_URL,
            json=status_update_payload,
            headers=token_auth_headers_admin,
        )
        assert response.status_code == HTTPStatus.NOT_FOUND
        assert response.json["message"] == "Could not find submissions 99998, 99999"

    @pytest.mark.uses_db
    def test_post_status_update_unknown_status(
        self, test_client, token_auth_headers_admin, status_update_payload
    ):
        """
        GIVEN an authenticated admin user
        WHEN a status update is posted with a status_internal_code that does not exist
        THEN the response is 404 with a message naming the unknown code
        """
        status_update_payload["status_internal_code"] = "not_a_status"
        response = test_client.post(
            STATUS_UPDATES_URL,
            json=status_update_payload,
            headers=token_auth_headers_admin,
        )
        assert response.status_code == HTTPStatus.NOT_FOUND
        assert response.json["message"] == (
            "Unable to find a status matching internal code not_a_status."
        )

    @pytest.mark.uses_db
    @pytest.mark.parametrize(
        "changes",
        [
            pytest.param({"submission_ids": []}, id="empty_submission_ids"),
            pytest.param({"submission_ids": None}, id="missing_submission_ids"),
            pytest.param({"effective_datetime": None}, id="missing_datetime"),
            pytest.param(
                {"effective_datetime": "2024-01-01T12:00:00"}, id="naive_datetime"
            ),
            pytest.param({"status_internal_code": None}, id="missing_status"),
            pytest.param({"comments": "x" * 5001}, id="comments_too_long"),
        ],
    )
    def test_post_status_update_invalid_payload(
        self,
        flask_app,
        test_client,
        token_auth_headers_admin,
        status_update_payload,
        changes,
    ):
        """
        GIVEN an authenticated admin user
        WHEN a status update is posted with an empty submission list, a missing required field, a timezone-naive datetime, or overly long comments (a None value means the field is omitted)
        THEN the response is 422 and nothing is saved
        """
        for key, value in changes.items():
            if value is None:
                del status_update_payload[key]
            else:
                status_update_payload[key] = value
        response = test_client.post(
            STATUS_UPDATES_URL,
            json=status_update_payload,
            headers=token_auth_headers_admin,
        )
        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        with flask_app.app_context():
            assert (
                db.session.get(Submission, UNUPDATED_SUBMISSION_ID).status_updates == []
            )

    @pytest.mark.uses_db
    def test_post_status_update_integrity_error(
        self, flask_app, test_client, token_auth_headers_admin, status_update_payload
    ):
        """
        GIVEN an authenticated admin user
        WHEN a status update POST triggers a database IntegrityError
        THEN the response is 500
        """
        with patch(
            "bikespace_api.statuses.statuses_routes.db.session.commit",
            side_effect=SaIntegrityError(None, None, Exception()),
        ):
            response = test_client.post(
                STATUS_UPDATES_URL,
                json=status_update_payload,
                headers=token_auth_headers_admin,
            )
        assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR
        assert response.json["status"] == "Internal Server Error"

    @pytest.mark.uses_db
    def test_post_status_update_changes_submission_status(
        self, test_client, token_auth_headers_admin, status_update_payload
    ):
        """
        GIVEN a submission with no status
        WHEN a past-dated status update is posted for it
        THEN GET '/api/v2/submissions/{submission_id}' shows the new status and lists the update
        """
        url = f"/api/v2/submissions/{UNUPDATED_SUBMISSION_ID}"
        assert test_client.get(url).json["status"] is None

        response = test_client.post(
            STATUS_UPDATES_URL,
            json=status_update_payload,
            headers=token_auth_headers_admin,
        )
        assert response.status_code == HTTPStatus.CREATED

        submission = test_client.get(url).json
        assert submission["status"]["internal_code"] == "reported_to_city"
        assert [
            u["id"] for u in submission["updates"] if u["type"] == "status_update"
        ] == [response.json["submission_status_update_id"]]
        assert submission["updates"][0]["user"] == admin_user["username"]

    @pytest.mark.uses_db
    def test_post_status_update_future_effective_datetime(
        self, test_client, token_auth_headers_admin, status_update_payload
    ):
        """
        GIVEN a submission with no status
        WHEN a future-dated (invalid) status update is posted for it
        THEN a 422 Unprocessable Entity response is received with a descriptive error message
        """
        url = f"/api/v2/submissions/{UNUPDATED_SUBMISSION_ID}"
        assert test_client.get(url).json["status"] is None
        status_update_payload["effective_datetime"] = (
            datetime.now(UTC) + timedelta(days=1)
        ).isoformat()

        response = test_client.post(
            STATUS_UPDATES_URL,
            json=status_update_payload,
            headers=token_auth_headers_admin,
        )
        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        assert json.loads(response.get_data())["status"] == "Unprocessable Entity"
        assert json.loads(response.get_data())["errors"]["json"]["effective_datetime"]
        assert re.search(
            r"datetime cannot be in the future",
            " ".join(
                json.loads(response.get_data())["errors"]["json"]["effective_datetime"]
            ),
            flags=re.IGNORECASE,
        )


class TestPostSubmissionComment:
    """Tests for POST /api/v2/submissions/comments"""

    @pytest.mark.uses_db
    def test_post_comment_without_user(
        self, flask_app, test_client, clean_db, comment_payload
    ):
        """
        GIVEN no authenticated user
        WHEN a valid comment is posted (with profanity in the comments)
        THEN the response is 201 and the comment is saved with no user, the linked submission, and censored comments
        """
        comment_payload["comments"] = "this rack is shit"
        response = test_client.post(COMMENTS_URL, json=comment_payload)
        assert response.status_code == HTTPStatus.CREATED
        assert response.json["status"] == "created"
        assert response.json["submission_ids"] == comment_payload["submission_ids"]

        with flask_app.app_context():
            comment = db.session.get(
                SubmissionComment, response.json["submission_comment_id"]
            )
            assert comment.user_id is None
            assert comment.user is None
            assert comment.submission_ids == [UNUPDATED_SUBMISSION_ID]
            assert comment.comments == "this rack is ****"
            assert comment.visibility == VisibilityStatus.PUBLIC

    @pytest.mark.uses_db
    def test_post_comment_with_user(
        self, flask_app, test_client, token_auth_headers_regular_user, comment_payload
    ):
        """
        GIVEN an authenticated regular user
        WHEN a valid comment is posted
        THEN the comment is saved and linked to that user
        """
        response = test_client.post(
            COMMENTS_URL, json=comment_payload, headers=token_auth_headers_regular_user
        )
        assert response.status_code == HTTPStatus.CREATED

        with flask_app.app_context():
            comment = db.session.get(
                SubmissionComment, response.json["submission_comment_id"]
            )
            assert comment.user_id == _get_user_id(non_admin_user["email"])
            assert comment.user.username == non_admin_user["username"]

    @pytest.mark.uses_db
    def test_post_private_comment_as_admin(
        self, flask_app, test_client, token_auth_headers_admin, comment_payload
    ):
        """
        GIVEN an authenticated admin user
        WHEN a comment is posted with visibility "private"
        THEN the comment is saved with PRIVATE visibility
        """
        comment_payload["visibility"] = "private"
        response = test_client.post(
            COMMENTS_URL, json=comment_payload, headers=token_auth_headers_admin
        )
        assert response.status_code == HTTPStatus.CREATED

        with flask_app.app_context():
            comment = db.session.get(
                SubmissionComment, response.json["submission_comment_id"]
            )
            assert comment.visibility == VisibilityStatus.PRIVATE

    @pytest.mark.uses_db
    @pytest.mark.parametrize("authenticated", [False, True], ids=["anonymous", "user"])
    def test_post_private_comment_requires_privileges(
        self,
        test_client,
        token_auth_headers_regular_user,
        comment_payload,
        authenticated,
    ):
        """
        GIVEN an anonymous user or an authenticated user without the SUPERUSER or EDITOR role
        WHEN a comment is posted with visibility "private"
        THEN the request is rejected as unauthorized or forbidden
        """
        comment_payload["visibility"] = "private"
        headers = (
            token_auth_headers_regular_user
            if authenticated
            else {"Accept": "application/json"}
        )
        response = test_client.post(COMMENTS_URL, json=comment_payload, headers=headers)
        assert response.status_code == HTTPStatus.FORBIDDEN

    @pytest.mark.uses_db
    @pytest.mark.parametrize(
        "changes",
        [
            pytest.param({"comments": None}, id="missing_comments"),
            pytest.param({"comments": "x" * 5001}, id="comments_too_long"),
            pytest.param({"visibility": None}, id="missing_visibility"),
            pytest.param({"visibility": "secret"}, id="invalid_visibility"),
            pytest.param({"submission_ids": []}, id="empty_submission_ids"),
            pytest.param({"effective_datetime": None}, id="missing_datetime"),
        ],
    )
    def test_post_comment_invalid_payload(
        self, flask_app, test_client, clean_db, comment_payload, changes
    ):
        """
        GIVEN no authenticated user
        WHEN a comment is posted with a missing required field, an invalid visibility, overly long comments, or an empty submission list (a None value means the field is omitted)
        THEN the response is 422 and nothing is saved
        """
        for key, value in changes.items():
            if value is None:
                del comment_payload[key]
            else:
                comment_payload[key] = value
        response = test_client.post(COMMENTS_URL, json=comment_payload)
        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        with flask_app.app_context():
            assert (
                db.session.get(Submission, UNUPDATED_SUBMISSION_ID).comment_updates
                == []
            )

    @pytest.mark.uses_db
    def test_post_comment_missing_submissions(
        self, test_client, clean_db, comment_payload
    ):
        """
        GIVEN no authenticated user
        WHEN a comment is posted referencing a submission that does not exist
        THEN the response is 404 with a message listing the missing id
        """
        comment_payload["submission_ids"] = [2, 99999]
        response = test_client.post(COMMENTS_URL, json=comment_payload)
        assert response.status_code == HTTPStatus.NOT_FOUND
        assert response.json["message"] == "Could not find submissions 99999"

    @pytest.mark.uses_db
    def test_post_comment_integrity_error(self, test_client, clean_db, comment_payload):
        """
        GIVEN no authenticated user
        WHEN a comment POST triggers a database IntegrityError
        THEN the response is 500
        """
        with patch(
            "bikespace_api.statuses.statuses_routes.db.session.commit",
            side_effect=SaIntegrityError(None, None, Exception()),
        ):
            response = test_client.post(COMMENTS_URL, json=comment_payload)
        assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR
        assert response.json["status"] == "Internal Server Error"

    @pytest.mark.uses_db
    def test_post_comment_future_effective_datetime(
        self, flask_app, test_client, clean_db, comment_payload
    ):
        """
        GIVEN a comment update with an (invalid) effective_datetime in the future
        WHEN the comment is posted
        THEN a 422 Unprocessable Entity response is received with a descriptive error message
        """
        comment_payload["effective_datetime"] = (
            datetime.now(UTC) + timedelta(days=1)
        ).isoformat()
        response = test_client.post(COMMENTS_URL, json=comment_payload)

        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        assert json.loads(response.get_data())["status"] == "Unprocessable Entity"
        assert json.loads(response.get_data())["errors"]["json"]["effective_datetime"]
        assert re.search(
            r"datetime cannot be in the future",
            " ".join(
                json.loads(response.get_data())["errors"]["json"]["effective_datetime"]
            ),
            flags=re.IGNORECASE,
        )
