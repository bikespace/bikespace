import csv
import json
import re
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from io import StringIO
from unittest.mock import patch

import pytest
from bikespace_api.admin.admin_models import User
from bikespace_api.seed import admin_user, non_admin_user
from bikespace_api.statuses.statuses_models import (
    BikeParkingStatus,
    ModerationStatus,
    SubmissionComment,
    SubmissionStatusUpdate,
    VisibilityStatus,
)
from bikespace_api.submissions.submissions_models import (
    IssueType,
    ParkingDuration,
    Submission,
)
from bikespace_api.submissions.submissions_routes import OperationType
from sqlalchemy.exc import IntegrityError as SaIntegrityError
from sqlalchemy_continuum import count_versions, version_class

from bikespace_api import db  # type: ignore


@pytest.fixture()
def dummy_submission():
    return {
        "latitude": 43.6532,
        "longitude": -79.3832,
        "issues": ["full"],
        "parking_duration": "minutes",
        "parking_time": "2023-08-19T15:17:17.234235+00:00",
        "comments": "test1",
    }


class TestGetSubmissions:
    "Tests for GET /api/v2/submissions"

    def test_get_submissions(self, test_client):
        """
        GIVEN a Flask application configured for testing
        WHEN GET '/api/v2/submissions' page is requested
        THEN check that the response is valid
        """
        response = test_client.get("/api/v2/submissions")
        assert response.status_code == HTTPStatus.OK
        assert response.headers["Content-Type"] == "application/json"
        assert all(k in response.json for k in ("pagination", "submissions"))
        assert isinstance(response.json["pagination"], dict)
        assert isinstance(response.json["submissions"], list)

        # check some specific properties from the seed data
        # to ensure they're properly represented in the list response
        seeded_submissions = {
            s["id"]: s for s in response.json["submissions"] if s["id"] <= 5
        }
        assert seeded_submissions[1]["version"] == 1
        assert seeded_submissions[1]["status"]["internal_code"] == "resolved"
        assert seeded_submissions[1]["public_update_count"] == 2
        assert seeded_submissions[2]["version"] == 1
        assert seeded_submissions[2]["status"] is None
        assert seeded_submissions[2]["public_update_count"] == 0
        assert seeded_submissions[4]["version"] == 2

    def test_get_submissions_accept_json(self, test_client):
        """
        GIVEN a Flask application configured for testing
        WHEN GET '/api/v2/submissions' page is requested
        THEN check that the response is valid
        """
        accept_header = {"Accept": "application/json"}
        response = test_client.get("/api/v2/submissions", headers=accept_header)
        response = test_client.get("/api/v2/submissions")
        assert response.status_code == HTTPStatus.OK
        assert response.headers["Content-Type"] == "application/json"
        assert all(k in response.json for k in ("pagination", "submissions"))
        assert isinstance(response.json["pagination"], dict)
        assert isinstance(response.json["submissions"], list)

    def test_get_submissions_accept_geojson(self, test_client):
        """
        GIVEN a Flask application configured for testing
        WHEN GET '/api/v2/submissions' page is requested with mimetype "application/geo+json"
        THEN check that the response is valid
        """
        accept_header = {"Accept": "application/geo+json"}
        response = test_client.get("/api/v2/submissions", headers=accept_header)
        assert response.status_code == HTTPStatus.OK
        assert response.headers["Content-Type"] == "application/geo+json"

    def test_get_submissions_geojson_empty_db(self, flask_app, test_client):
        """
        GIVEN a Flask application configured for testing
        WHEN the GeoJSON submissions endpoint is requested with no submissions in the DB
        THEN check that the response is an empty GeoJSON FeatureCollection
        """
        with flask_app.app_context():
            with patch(
                "bikespace_api.submissions.submissions_routes.Submission.query"
            ) as mock_query:
                mock_query.all.return_value = []
                response = test_client.get(
                    "/api/v2/submissions",
                    headers={"Accept": "application/geo+json"},
                )
        assert response.status_code == HTTPStatus.OK
        assert response.headers["Content-Type"] == "application/geo+json"
        data = json.loads(response.get_data())
        assert data["type"] == "FeatureCollection"
        assert data["features"] == []

    def test_get_submission_accept_csv(self, test_client):
        """
        GIVEN a Flask application configured for testing
        WHEN GET '/api/v2/submissions' page is requested with mimetype "text/csv"
        THEN check that the response is valid
        """
        accept_header = {"Accept": "text/csv"}
        response = test_client.get("/api/v2/submissions", headers=accept_header)
        assert response.status_code == HTTPStatus.OK
        assert response.mimetype == "text/csv"

    def test_get_submissions_with_offset_limit(self, test_client):
        """
        GIVEN a Flask application configured for testing
        WHEN GET '/api/v2/submissions' page is requested with the "offset" url parameter specified
        THEN check that the response is valid
        """
        target_limit = 2
        response = test_client.get(f"/api/v2/submissions?offset=1&limit={target_limit}")
        assert response.status_code == HTTPStatus.OK
        assert response.headers["Content-Type"] == "application/json"
        assert all(k in response.json for k in ("pagination", "submissions"))
        assert isinstance(response.json["pagination"], dict)
        assert isinstance(response.json["submissions"], list)
        assert len(response.json["submissions"]) == target_limit


class TestPostSubmission:
    """Tests for POST /api/v2/submissions"""

    @pytest.mark.uses_db
    def test_post_submissions_without_user(
        self, flask_app, test_client, dummy_submission, clean_db
    ):
        """
        GIVEN a Flask application configured for testing
        WHEN a new submission is posted without a user being logged in
        THEN the correct response is received and the submission is entered into the database
        """
        with flask_app.app_context():
            response = test_client.post("/api/v2/submissions", json=dummy_submission)
            current_datetime = datetime.now(UTC)
            # submission_id property from post-submit response used here for testing but is also used by frontend to display post-submission link to dashboard
            new_submission = Submission.query.filter_by(
                id=response.json["submission_id"]
            ).first()

        assert response.status_code == HTTPStatus.CREATED
        assert response.json["status"] == "created"
        assert new_submission.latitude == dummy_submission["latitude"]
        assert new_submission.longitude == dummy_submission["longitude"]
        assert new_submission.issues == [IssueType.FULL]
        assert new_submission.parking_duration == ParkingDuration(
            dummy_submission["parking_duration"]
        )
        assert new_submission.parking_time == datetime.fromisoformat(
            dummy_submission["parking_time"]
        )
        assert new_submission.comments == dummy_submission["comments"]
        assert (
            current_datetime - new_submission.submitted_datetime
        ).total_seconds() < 1
        assert new_submission.user_id is None

    @pytest.mark.uses_db
    def test_post_submissions_with_user(
        self,
        flask_app,
        test_client,
        token_auth_headers_admin,
        dummy_submission,
        clean_db,
    ):
        """
        GIVEN a Flask application configured for testing
        WHEN a new submission is posted with a user being logged in
        THEN the correct response is received and the submission is entered into the database
        """
        with flask_app.app_context():
            response = test_client.post(
                "/api/v2/submissions",
                json=dummy_submission,
                headers=token_auth_headers_admin,
            )
            current_datetime = datetime.now(UTC)
            # submission_id property from post-submit response used here for testing but is also used by frontend to display post-submission link to dashboard
            new_submission = Submission.query.filter_by(
                id=response.json["submission_id"]
            ).first()

        assert response.status_code == HTTPStatus.CREATED
        assert response.json["status"] == "created"
        assert new_submission.latitude == dummy_submission["latitude"]
        assert new_submission.longitude == dummy_submission["longitude"]
        assert new_submission.issues == [IssueType.FULL]
        assert new_submission.parking_duration == ParkingDuration(
            dummy_submission["parking_duration"]
        )
        assert new_submission.parking_time == datetime.fromisoformat(
            dummy_submission["parking_time"]
        )
        assert new_submission.comments == dummy_submission["comments"]
        assert (
            current_datetime - new_submission.submitted_datetime
        ).total_seconds() < 1
        assert isinstance(new_submission.user_id, int)

    @pytest.mark.uses_db
    def test_post_submissions_integrity_error(
        self, flask_app, test_client, dummy_submission, clean_db
    ):
        """
        GIVEN a Flask application configured for testing
        WHEN a POST to '/api/v2/submissions' triggers a database IntegrityError
        THEN check that the response returns a 500 error status
        """
        with (
            flask_app.app_context(),
            patch(
                "bikespace_api.submissions.submissions_routes.db.session.commit",
                side_effect=SaIntegrityError(None, None, Exception()),
            ),
        ):
            response = test_client.post("/api/v2/submissions", json=dummy_submission)

        assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR
        assert json.loads(response.get_data())["status"] == "Internal Server Error"

    @pytest.mark.uses_db
    def test_future_dated_parking_time_rejected_api(
        self, flask_app, test_client, dummy_submission, clean_db
    ):
        """
        GIVEN a Flask application configured for testing
        WHEN a new submission is posted with a parking_time in the future
        THEN a 422 Unprocessable Entity response is received with a descriptive error message
        """
        dummy_submission["parking_time"] = (
            datetime.now(UTC) + timedelta(days=1)
        ).isoformat()
        with flask_app.app_context():
            response = test_client.post("/api/v2/submissions", json=dummy_submission)

        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        assert json.loads(response.get_data())["status"] == "Unprocessable Entity"
        assert json.loads(response.get_data())["errors"]["json"]["parking_time"]
        assert re.search(
            r"datetime cannot be in the future",
            " ".join(json.loads(response.get_data())["errors"]["json"]["parking_time"]),
            flags=re.IGNORECASE,
        )


class TestGetSubmissionWithID:
    """Tests for GET /api/v2/submissions/{submission_id}"""

    @pytest.mark.parametrize("target_id", [1, 4])
    def test_get_submissions_with_id(self, test_client, target_id):
        response = test_client.get(f"/api/v2/submissions/{target_id}")
        assert response.status_code == HTTPStatus.OK
        assert response.headers["Content-Type"] == "application/json"
        assert all(
            k in response.json
            for k in (
                "id",
                "latitude",
                "longitude",
                "issues",
                "parking_duration",
                "parking_time",
                "comments",
                "submitted_datetime",
            )
        )
        assert response.json["id"] == target_id
        assert isinstance(response.json["latitude"], float)
        assert isinstance(response.json["longitude"], float)
        assert isinstance(response.json["issues"], list)
        assert isinstance(response.json["parking_duration"], str)
        assert isinstance(response.json["parking_time"], str)
        assert isinstance(response.json["comments"], str)
        assert isinstance(response.json["submitted_datetime"], (type(None), str))

    def test_get_nonexistent_submission_with_id(self, test_client, flask_app):
        """
        GIVEN a Flask application configured for testing
        GIVEN a submission ID that does not exist
        WHEN GET '/api/v2/submissions/{submission_id}' endpoint is requested
        THEN check that the response returns an error to show that the submission was not found
        """
        nonexistent_submission_id = 99999
        with flask_app.app_context():
            assert (
                Submission.query.filter_by(id=nonexistent_submission_id).first() is None
            )

        response = test_client.get(f"/api/v2/submissions/{nonexistent_submission_id}")
        assert response.status_code == HTTPStatus.NOT_FOUND

    @pytest.mark.uses_db
    @pytest.mark.parametrize("authenticated", [False, True], ids=["anonymous", "user"])
    def test_moderated_updates_hidden_for_non_moderators(
        self,
        test_client,
        token_auth_headers_regular_user,
        authenticated,
    ):
        """
        GIVEN a Flask application configured for testing
        GIVEN a Submission that exists with flagged and blocked SubmissionComments and SubmissionStatusUpdates
        GIVEN an anonymous user or an authenticated user without the SUPERUSER or EDITOR role
        WHEN GET '/api/v2/submissions/{submission_id}' endpoint is requested
        THEN no updates with a moderation status are shown, but unmoderated updates of both types are
        """
        target_id = 1  # moderated comments and status updates added in seed.py
        headers = (
            token_auth_headers_regular_user
            if authenticated
            else {"Accept": "application/json"}
        )
        response = test_client.get(f"/api/v2/submissions/{target_id}", headers=headers)
        assert response.status_code == HTTPStatus.OK
        updates = response.json["updates"]
        assert all(u["moderation_status"] is None for u in updates)
        assert {u["type"] for u in updates} == {"status_update", "comment"}
        assert response.json["public_update_count"] == 2

    @pytest.mark.uses_db
    def test_moderated_updates_shown_for_moderators(
        self, test_client, token_auth_headers_admin
    ):
        """
        GIVEN a Flask application configured for testing
        GIVEN a Submission that exists with flagged and blocked SubmissionComments and SubmissionStatusUpdates
        GIVEN a moderator user, i.e. with the SUPERUSER or EDITOR role
        WHEN GET '/api/v2/submissions/{submission_id}' endpoint is requested
        THEN flagged, blocked, and unmoderated updates of both types are shown
        """
        target_id = 1  # moderated comments and status updates added in seed.py
        response = test_client.get(
            f"/api/v2/submissions/{target_id}",
            headers=token_auth_headers_admin,
        )
        assert response.status_code == HTTPStatus.OK
        updates = response.json["updates"]
        expected_moderation_statuses = {None} | {s.value for s in ModerationStatus}
        for update_type in ("status_update", "comment"):
            assert {
                u["moderation_status"] for u in updates if u["type"] == update_type
            } == expected_moderation_statuses
        assert response.json["public_update_count"] == 2

    @pytest.mark.uses_db
    @pytest.mark.parametrize("authenticated", [False, True], ids=["anonymous", "user"])
    def test_private_comments_hidden_for_non_moderators(
        self,
        test_client,
        token_auth_headers_regular_user,
        authenticated,
    ):
        """
        GIVEN a Flask application configured for testing
        GIVEN a Submission that exists with both public and private SubmissionComments
        GIVEN an anonymous user or an authenticated user without the SUPERUSER or EDITOR role
        WHEN GET '/api/v2/submissions/{submission_id}' endpoint is requested
        THEN only public SubmissionComments are shown
        """
        target_id = 1  # public and private comments added in seed.py
        headers = (
            token_auth_headers_regular_user
            if authenticated
            else {"Accept": "application/json"}
        )
        response = test_client.get(f"/api/v2/submissions/{target_id}", headers=headers)
        assert response.status_code == HTTPStatus.OK
        assert response.headers["Content-Type"] == "application/json"
        comment_updates = [
            u for u in response.json["updates"] if u["type"] == "comment"
        ]
        assert all(
            comment["visibility"] == VisibilityStatus.PUBLIC.value
            for comment in comment_updates
        )

    @pytest.mark.uses_db
    def test_private_comments_shown_for_moderators(
        self, test_client, token_auth_headers_admin
    ):
        """
        GIVEN a Flask application configured for testing
        GIVEN a Submission that exists with both public and private SubmissionComments
        GIVEN a moderator user, i.e. with the SUPERUSER or EDITOR role
        WHEN GET '/api/v2/submissions/{submission_id}' endpoint is requested
        THEN both public and private SubmissionComments are shown
        """
        target_id = 1  # public and private comments added in seed.py
        response = test_client.get(
            f"/api/v2/submissions/{target_id}",
            headers=token_auth_headers_admin,
        )
        assert response.status_code == HTTPStatus.OK
        assert response.headers["Content-Type"] == "application/json"
        comment_updates = [
            u for u in response.json["updates"] if u["type"] == "comment"
        ]
        assert any(
            comment["visibility"] == VisibilityStatus.PUBLIC.value
            for comment in comment_updates
        )
        assert any(
            comment["visibility"] == VisibilityStatus.PRIVATE.value
            for comment in comment_updates
        )


class TestPatchOrDeleteSubmission:
    """Tests for PATCH/DELETE /api/v2/submissions"""

    @pytest.mark.uses_db
    def test_patch_submission(
        self,
        flask_app,
        test_client,
        token_auth_headers_admin,
        dummy_submission,
        clean_db,
    ):
        """
        GIVEN a Flask application configured for testing
        WHEN a submission is patched (including the comment field)
        THEN the correct response is received and the submission is updated in the database
        """
        with flask_app.app_context():
            # create new submission
            response_create = test_client.post(
                "/api/v2/submissions",
                json=dummy_submission,
                headers=token_auth_headers_admin,
            )
            assert response_create.status_code == HTTPStatus.CREATED
            submission_id = response_create.json["submission_id"]

            # patch submission
            updated_issues = [IssueType.NOT_PROVIDED, IssueType.DAMAGED]
            updated_content = {
                "comments": "updated comment",
                "issues": [str(issue.value) for issue in updated_issues],
            }
            response_update = test_client.patch(
                f"/api/v2/submissions/{submission_id}",
                json=updated_content,
                headers=token_auth_headers_admin,
            )
            assert response_update.status_code == HTTPStatus.OK
            assert response_update.json["status"] == "updated"
            assert response_update.json["submission_id"] == submission_id

            # get submission from database
            updated_submission = Submission.query.filter_by(id=submission_id).first()
            assert updated_submission.comments == updated_content["comments"]
            assert updated_submission.issues == updated_issues
            assert count_versions(updated_submission) == 2

    @pytest.mark.uses_db
    def test_patch_submission_fails_without_auth(
        self,
        flask_app,
        test_client,
        dummy_submission,
        clean_db,
    ):
        """
        GIVEN a Flask application configured for testing
        WHEN a PATCH request for a submission is sent with authentication
        THEN the endpoint returns a 401 Unauthorized and does not change the submission
        """
        with flask_app.app_context():
            # create new submission
            response_create = test_client.post(
                "/api/v2/submissions",
                json=dummy_submission,
            )
            assert response_create.status_code == HTTPStatus.CREATED
            submission_id = response_create.json["submission_id"]

            # patch submission without auth
            updated_issues = [IssueType.NOT_PROVIDED, IssueType.DAMAGED]
            updated_content = {
                "comments": "updated comment",
                "issues": [str(issue.value) for issue in updated_issues],
            }
            response_update = test_client.patch(
                f"/api/v2/submissions/{submission_id}",
                json=updated_content,
                # no token header
            )
            assert response_update.status_code == HTTPStatus.UNAUTHORIZED

            # get submission from database
            updated_submission = Submission.query.filter_by(id=submission_id).first()
            assert updated_submission.comments == dummy_submission["comments"]
            assert updated_submission.issues == [IssueType.FULL]
            assert count_versions(updated_submission) == 1

    @pytest.mark.uses_db
    def test_patch_submission_fails_without_correct_role(
        self,
        flask_app,
        test_client,
        dummy_submission,
        token_auth_headers_regular_user,
        clean_db,
    ):
        """
        GIVEN a Flask application configured for testing
        WHEN a PATCH request for a submission is sent with authentication for a user without the correct role
        THEN the endpoint returns a 403 Forbidden and does not change the submission
        """
        with flask_app.app_context():
            # create new submission
            response_create = test_client.post(
                "/api/v2/submissions",
                json=dummy_submission,
                headers=token_auth_headers_regular_user,
            )
            assert response_create.status_code == HTTPStatus.CREATED
            submission_id = response_create.json["submission_id"]

            # patch submission without auth
            updated_issues = [IssueType.NOT_PROVIDED, IssueType.DAMAGED]
            updated_content = {
                "comments": "updated comment",
                "issues": [str(issue.value) for issue in updated_issues],
            }
            response_update = test_client.patch(
                f"/api/v2/submissions/{submission_id}",
                json=updated_content,
                headers=token_auth_headers_regular_user,
            )
            assert response_update.status_code == HTTPStatus.FORBIDDEN

            # get submission from database
            updated_submission = Submission.query.filter_by(id=submission_id).first()
            assert updated_submission.comments == dummy_submission["comments"]
            assert updated_submission.issues == [IssueType.FULL]
            assert count_versions(updated_submission) == 1

    @pytest.mark.uses_db
    def test_patch_nonexistent_submission(
        self,
        flask_app,
        test_client,
        token_auth_headers_admin,
        clean_db,
    ):
        """
        GIVEN a Flask application configured for testing
        GIVEN a submission ID that does not exist
        WHEN PATCH '/api/v2/submissions/{submission_id}' endpoint is requested
        THEN check that the response returns an error to show that the submission was not found
        """
        nonexistent_submission_id = 99999
        with flask_app.app_context():
            assert (
                Submission.query.filter_by(id=nonexistent_submission_id).first() is None
            )

        updated_content = {"comments": "This submission does not exist!"}
        response = test_client.patch(
            f"/api/v2/submissions/{nonexistent_submission_id}",
            json=updated_content,
            headers=token_auth_headers_admin,
        )
        assert response.status_code == HTTPStatus.NOT_FOUND

    @pytest.mark.uses_db
    def test_patch_submission_integrity_error(
        self,
        flask_app,
        test_client,
        dummy_submission,
        token_auth_headers_admin,
        clean_db,
    ):
        """
        GIVEN a Flask application configured for testing
        WHEN PATCH '/api/v2/submissions/{submission_id}' triggers a database IntegrityError
        THEN check that the response returns a 500 error status
        """
        with flask_app.app_context():
            # create new submission
            response_create = test_client.post(
                "/api/v2/submissions",
                json=dummy_submission,
                headers=token_auth_headers_admin,
            )
            assert response_create.status_code == HTTPStatus.CREATED
            submission_id = response_create.json["submission_id"]

            # call PATCH endpoint with integrity error
            with patch(
                "bikespace_api.submissions.submissions_routes.db.session.commit",
                side_effect=SaIntegrityError(None, None, Exception()),
            ):
                updated_content = {"comments": "This submission does not exist!"}
                response_patch = test_client.patch(
                    f"/api/v2/submissions/{submission_id}",
                    json=updated_content,
                    headers=token_auth_headers_admin,
                )

            assert response_patch.status_code == HTTPStatus.INTERNAL_SERVER_ERROR
            assert response_patch.json["status"] == "Internal Server Error"

    @pytest.mark.uses_db
    @pytest.mark.parametrize(
        "read_only_field",
        [
            {"user": "someone_else"},
            {"status": {"code": "resolved_success"}},
        ],
        ids=["user", "status"],
    )
    def test_patch_submission_rejects_read_only_fields(
        self,
        flask_app,
        test_client,
        dummy_submission,
        token_auth_headers_admin,
        read_only_field,
        clean_db,
    ):
        """
        GIVEN a Flask application configured for testing
        WHEN PATCH '/api/v2/submissions/{submission_id}' includes a read-only field
        THEN check that the request is rejected as invalid and the submission is unchanged
        """
        with flask_app.app_context():
            response_create = test_client.post(
                "/api/v2/submissions",
                json=dummy_submission,
                headers=token_auth_headers_admin,
            )
            assert response_create.status_code == HTTPStatus.CREATED
            submission_id = response_create.json["submission_id"]

            response_patch = test_client.patch(
                f"/api/v2/submissions/{submission_id}",
                json=read_only_field,
                headers=token_auth_headers_admin,
            )
            assert response_patch.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

            submission = db.session.get(Submission, submission_id)
            assert submission.version == 1

    @pytest.mark.uses_db
    @pytest.mark.parametrize(
        "read_only_field",
        [
            {"user": "someone_else"},
            {"status": {"code": "resolved_success"}},
        ],
        ids=["user", "status"],
    )
    def test_post_submission_rejects_read_only_fields(
        self,
        test_client,
        dummy_submission,
        read_only_field,
        clean_db,
    ):
        """
        GIVEN a Flask application configured for testing
        WHEN POST '/api/v2/submissions' includes a read-only field
        THEN check that the request is rejected as invalid
        """
        response = test_client.post(
            "/api/v2/submissions",
            json=dummy_submission | read_only_field,
        )
        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

    @pytest.mark.uses_db
    def test_delete_submission(
        self,
        flask_app,
        test_client,
        token_auth_headers_admin,
        dummy_submission,
        clean_db,
    ):
        """
        GIVEN a Flask application configured for testing
        WHEN a submission is deleted
        THEN the correct response is received, the submission is deleted in the database, but remains in the version history
        """
        with flask_app.app_context():
            # create new submission
            response_create = test_client.post(
                "/api/v2/submissions",
                json=dummy_submission,
                headers=token_auth_headers_admin,
            )
            assert response_create.status_code == HTTPStatus.CREATED
            submission_id = response_create.json["submission_id"]

            # delete submission
            response_delete = test_client.delete(
                f"/api/v2/submissions/{submission_id}",
                headers=token_auth_headers_admin,
            )
            assert response_delete.status_code == HTTPStatus.OK
            assert response_delete.json["status"] == "deleted"
            assert response_delete.json["submission_id"] == submission_id

            # check submission is deleted
            updated_submission = Submission.query.filter_by(id=submission_id).first()
            assert updated_submission is None

            # check submission still returns version history
            response_history = test_client.get(
                f"/api/v2/submissions/{submission_id}/history"
            )
            assert response_history.status_code == HTTPStatus.OK
            assert len(response_history.json[0]) > 1

    @pytest.mark.uses_db
    def test_delete_submission_fails_without_auth(
        self,
        flask_app,
        test_client,
        dummy_submission,
        clean_db,
    ):
        """
        GIVEN a Flask application configured for testing
        WHEN a DELETE request for a submission is made without authentication
        THEN the endpoint returns a 401 Unauthorized and does not delete the submission
        """
        with flask_app.app_context():
            # create new submission
            response_create = test_client.post(
                "/api/v2/submissions",
                json=dummy_submission,
            )
            assert response_create.status_code == HTTPStatus.CREATED
            submission_id = response_create.json["submission_id"]

            # delete submission
            response_delete = test_client.delete(
                f"/api/v2/submissions/{submission_id}",
                headers={"Accept": "application/json"},
            )
            assert response_delete.status_code == HTTPStatus.UNAUTHORIZED

            # check submission is not deleted
            updated_submission = Submission.query.filter_by(id=submission_id).first()
            assert updated_submission is not None

    @pytest.mark.uses_db
    def test_delete_submission_fails_without_correct_role(
        self,
        flask_app,
        test_client,
        dummy_submission,
        token_auth_headers_regular_user,
        clean_db,
    ):
        """
        GIVEN a Flask application configured for testing
        WHEN a DELETE request for a submission is made by a user without the proper role
        THEN the endpoint returns a 403 Forbidden and does not delete the submission
        """
        with flask_app.app_context():
            # create new submission
            response_create = test_client.post(
                "/api/v2/submissions",
                json=dummy_submission,
                headers=token_auth_headers_regular_user,
            )
            assert response_create.status_code == HTTPStatus.CREATED
            submission_id = response_create.json["submission_id"]

            # delete submission
            response_delete = test_client.delete(
                f"/api/v2/submissions/{submission_id}",
                headers=token_auth_headers_regular_user,
            )
            assert response_delete.status_code == HTTPStatus.FORBIDDEN

            # check submission is not deleted
            updated_submission = Submission.query.filter_by(id=submission_id).first()
            assert updated_submission is not None

    @pytest.mark.uses_db
    def test_delete_nonexistent_submission(
        self,
        flask_app,
        test_client,
        token_auth_headers_admin,
        clean_db,
    ):
        """
        GIVEN a Flask application configured for testing
        GIVEN a submission ID that does not exist
        WHEN DELETE '/api/v2/submissions/{submission_id}' endpoint is requested
        THEN check that the response returns an error to show that the submission was not found
        """
        nonexistent_submission_id = 99999
        with flask_app.app_context():
            assert (
                Submission.query.filter_by(id=nonexistent_submission_id).first() is None
            )

        response = test_client.delete(
            f"/api/v2/submissions/{nonexistent_submission_id}",
            headers=token_auth_headers_admin,
        )
        assert response.status_code == HTTPStatus.NOT_FOUND

    @pytest.mark.uses_db
    def test_delete_submission_integrity_error(
        self,
        flask_app,
        test_client,
        dummy_submission,
        token_auth_headers_admin,
        clean_db,
    ):
        """
        GIVEN a Flask application configured for testing
        WHEN DELETE '/api/v2/submissions/{submission_id}' triggers a database IntegrityError
        THEN check that the response returns a 500 error status
        """
        with flask_app.app_context():
            # create new submission
            response_create = test_client.post(
                "/api/v2/submissions",
                json=dummy_submission,
                headers=token_auth_headers_admin,
            )
            assert response_create.status_code == HTTPStatus.CREATED
            submission_id = response_create.json["submission_id"]

            # call DELETE endpoint with integrity error
            with patch(
                "bikespace_api.submissions.submissions_routes.db.session.commit",
                side_effect=SaIntegrityError(None, None, Exception()),
            ):
                response_patch = test_client.delete(
                    f"/api/v2/submissions/{submission_id}",
                    headers=token_auth_headers_admin,
                )

            assert response_patch.status_code == HTTPStatus.INTERNAL_SERVER_ERROR
            assert response_patch.json["status"] == "Internal Server Error"


class TestGetSubmissionHistory:
    """Tests for GET /api/v2/submissions/{submission_id}/history"""

    @pytest.mark.uses_db
    def test_get_submission_history(self, flask_app, test_client, clean_db):
        """
        GIVEN a Flask application and a Submission entry configured for testing
        GIVEN database actions for that Submission to create, update, and delete
        WHEN GET '/api/v2/submissions/{submission_id}/history' data is requested
        THEN check that the response is valid for each of the create, update, and delete actions
        """
        with flask_app.app_context():
            # create a new submission for testing
            initial_comment = "history test - create"
            db.session.add(
                Submission(
                    43.1234,
                    -79.1234,
                    [IssueType.ABANDONDED],
                    ParkingDuration.MINUTES,
                    datetime.now(),
                    initial_comment,
                )
            )
            db.session.commit()
            test_submission = Submission.query.filter_by(
                comments=initial_comment
            ).first()
            submission_id = test_submission.id

            # request the edit history - should show one create action
            response_create = test_client.get(
                f"/api/v2/submissions/{submission_id}/history"
            )
            result_create = json.loads(response_create.get_data())
            assert response_create.status_code == HTTPStatus.OK
            assert response_create.headers["Content-Type"] == "application/json"
            assert len(result_create) == 1
            assert all(
                k in result_create[0] for k in ("operation_description", "changes")
            )
            assert (
                result_create[0]["operation_description"] == OperationType.CREATE.name
            )
            assert len(result_create[0]["changes"]) > 0

            # modify a property - should show an additional update action
            test_submission.comments = "history test - update"
            db.session.commit()

            response_update = test_client.get(
                f"/api/v2/submissions/{submission_id}/history"
            )
            result_update = json.loads(response_update.get_data())
            assert response_update.status_code == HTTPStatus.OK
            assert response_update.headers["Content-Type"] == "application/json"
            assert len(result_update) == 2
            assert all(
                k in result_update[1] for k in ("operation_description", "changes")
            )
            assert (
                result_update[1]["operation_description"] == OperationType.UPDATE.name
            )
            assert len(result_update[1]["changes"]) == 1  # update to comment only

            # delete the submission - should show an additional delete action
            # confirms that the view queries on the history table, since the submission table will not return a result for a deleted entry
            db.session.delete(test_submission)
            db.session.commit()

            response_delete = test_client.get(
                f"/api/v2/submissions/{submission_id}/history"
            )
            result_delete = json.loads(response_delete.get_data())

            assert response_delete.status_code == HTTPStatus.OK
            assert response_delete.headers["Content-Type"] == "application/json"
            assert len(result_delete) == 3
            assert all(
                k in result_delete[2] for k in ("operation_description", "changes")
            )
            assert (
                result_delete[2]["operation_description"] == OperationType.DELETE.name
            )
            assert (
                len(result_delete[2]["changes"]) == 0
            )  # no changes for delete action since it applies record-wide


class TestRollback:
    """Tests rollback functionality. Not currently implemented in routes."""

    @pytest.mark.uses_db
    def test_rollback_change(self, flask_app, test_client, clean_db):
        """
        GIVEN a Flask application and a Submission entry configured for testing
        GIVEN a history of more than one change to the Submission, including a create, update, and delete
        WHEN a series of non-sequential reverts is requested for all three operation types using sqlalchemy_continuum
        THEN check that the Submission and its version history table are properly updated
        """
        with flask_app.app_context():
            # create a new submission for testing
            initial_comment = "rollback test - create"
            db.session.add(
                Submission(
                    43.1234,
                    -79.1234,
                    [IssueType.OTHER],
                    ParkingDuration.MINUTES,
                    datetime.now(),
                    initial_comment,
                )
            )
            db.session.commit()
            test_submission = Submission.query.filter_by(
                comments=initial_comment
            ).first()
            submission_id = test_submission.id

            # set up class and query to get versions
            # you can also query on Submission.versions but querying on SubmissionVersion is more robust since it still works if the Submission has been deleted
            SubmissionVersion = version_class(Submission)
            versions_query = SubmissionVersion.query.filter_by(
                id=submission_id
            ).order_by(SubmissionVersion.transaction_id)
            submission_query = Submission.query.filter_by(id=submission_id)

            # modify a property
            update_comment = "rollback test - update"
            test_submission.comments = update_comment
            db.session.commit()

            # delete the submission
            db.session.delete(test_submission)
            db.session.commit()

            # at this point there should be three versions: create, update, and delete
            assert versions_query.count() == 3

            # revert from delete (v3) to create (v1) - adds an additional version
            versions_query.first().revert()
            db.session.commit()

            assert submission_query.first().comments == initial_comment
            assert versions_query.count() == 4

            # v5: revert from v4 to update (v2)
            versions_query.all()[1].revert()
            db.session.commit()

            assert submission_query.first().comments == update_comment
            assert versions_query.count() == 5

            # v6: revert to delete (v3)
            versions_query.all()[2].revert()
            db.session.commit()

            assert submission_query.first() is None
            assert versions_query.count() == 6


# STATUS AND UPDATE OUTPUT
# ------------------------

# see seed.py: submission 1 has a "resolved" status update and a comment by the admin user; submissions 2-4 have no updates
SUBMISSION_WITH_UPDATES_ID = 1
SUBMISSION_WITHOUT_UPDATES_ID = 2
STATUS_DISPLAY_FIELDS = {
    "code",
    "label",
    "internal_code",
    "description",
    "hide_by_default",
}


class TestSubmissionStatusOutput:
    """Tests for status, status_updates, and comment_updates in GET /api/v2/submissions and GET /api/v2/submissions/{submission_id}"""

    @pytest.mark.uses_db
    def test_single_submission_with_updates(
        self, test_client, clean_db, token_auth_headers_admin
    ):
        """
        GIVEN a seeded submission with at least one status update and at least one comment by the admin user
        WHEN GET '/api/v2/submissions/{submission_id}' is requested
        THEN the response includes the current status (display fields only) and full lists of status updates and comments, each with the author's username
        """
        response = test_client.get(
            f"/api/v2/submissions/{SUBMISSION_WITH_UPDATES_ID}",
            headers=token_auth_headers_admin,
        )
        assert response.status_code == HTTPStatus.OK
        data = response.json

        assert set(data["status"]) == STATUS_DISPLAY_FIELDS
        assert data["status"]["internal_code"] == "resolved"
        assert data["status"]["code"] == "resolved_success"
        assert data["status"]["label"] == "Resolved"

        valid_status_updates = [
            u
            for u in data["updates"]
            if u["type"] == "status_update" and u["moderation_status"] is None
        ]
        assert len(valid_status_updates) == 1
        status_update = valid_status_updates[0]
        assert status_update["user"] == admin_user["username"]
        assert status_update["comments"] == "status update 1"
        assert status_update["submission_ids"] == [SUBMISSION_WITH_UPDATES_ID]
        assert status_update["status"] == data["status"]
        assert status_update["moderation_status"] is None
        assert all(
            k in status_update
            for k in ("id", "effective_datetime", "submitted_datetime")
        )
        assert "status_internal_code" not in status_update  # load only

        valid_comment_updates = [
            u
            for u in data["updates"]
            if u["type"] == "comment"
            and u["moderation_status"] is None
            and u["visibility"] == VisibilityStatus.PUBLIC.value
        ]
        assert len(valid_comment_updates) == 1
        comment = valid_comment_updates[0]
        assert comment["user"] == admin_user["username"]
        assert comment["comments"] == "comment update 1"
        assert comment["visibility"] == "public"
        assert comment["submission_ids"] == [SUBMISSION_WITH_UPDATES_ID]

    @pytest.mark.uses_db
    def test_single_submission_without_updates(self, test_client, clean_db):
        """
        GIVEN a seeded submission with no status updates or comments
        WHEN GET '/api/v2/submissions/{submission_id}' is requested
        THEN status is null and the update lists are empty
        """
        response = test_client.get(
            f"/api/v2/submissions/{SUBMISSION_WITHOUT_UPDATES_ID}"
        )
        assert response.status_code == HTTPStatus.OK
        assert response.json["status"] is None
        assert response.json["updates"] == []

    @pytest.mark.uses_db
    def test_single_submission_anonymous_comment(self, test_client, clean_db):
        """
        GIVEN a comment posted without an authenticated user
        WHEN GET '/api/v2/submissions/{submission_id}' is requested
        THEN the comment is listed with a null user
        """
        response_comment = test_client.post(
            "/api/v2/submissions/comments",
            json={
                "submission_ids": [SUBMISSION_WITHOUT_UPDATES_ID],
                "comments": "anonymous comment",
                "visibility": "public",
                "effective_datetime": "2024-01-01T12:00:00+00:00",
            },
        )
        assert response_comment.status_code == HTTPStatus.CREATED

        response = test_client.get(
            f"/api/v2/submissions/{SUBMISSION_WITHOUT_UPDATES_ID}"
        )
        comment_updates = [
            u for u in response.json["updates"] if u["type"] == "comment"
        ]
        (comment,) = comment_updates
        assert comment["comments"] == "anonymous comment"
        assert comment["user"] is None

    @pytest.mark.uses_db
    def test_list_json_status(self, test_client, clean_db):
        """
        GIVEN the seeded submissions
        WHEN GET '/api/v2/submissions' is requested as JSON
        THEN each submission has a status (null when there are no updates) and the full update lists are not included
        """
        response = test_client.get("/api/v2/submissions")
        assert response.status_code == HTTPStatus.OK
        submissions = {s["id"]: s for s in response.json["submissions"]}

        assert set(submissions[SUBMISSION_WITH_UPDATES_ID]["status"]) == (
            STATUS_DISPLAY_FIELDS
        )
        assert submissions[SUBMISSION_WITH_UPDATES_ID]["status"]["internal_code"] == (
            "resolved"
        )
        assert submissions[SUBMISSION_WITHOUT_UPDATES_ID]["status"] is None
        for submission in submissions.values():
            assert "updates" not in submission

    @pytest.mark.uses_db
    def test_list_geojson_status(self, test_client, clean_db):
        """
        GIVEN the seeded submissions
        WHEN GET '/api/v2/submissions' is requested as GeoJSON
        THEN each feature's properties include the status (null when there are no updates) but not the full update lists
        """
        response = test_client.get(
            "/api/v2/submissions", headers={"Accept": "application/geo+json"}
        )
        assert response.status_code == HTTPStatus.OK
        properties = {
            f["properties"]["id"]: f["properties"]
            for f in json.loads(response.get_data())["features"]
        }

        assert properties[SUBMISSION_WITH_UPDATES_ID]["status"]["internal_code"] == (
            "resolved"
        )
        assert properties[SUBMISSION_WITHOUT_UPDATES_ID]["status"] is None
        for submission in properties.values():
            assert "updates" not in submission

    @pytest.mark.uses_db
    def test_list_csv_status_columns(self, test_client, clean_db):
        """
        GIVEN the seeded submissions
        WHEN GET '/api/v2/submissions' is requested as CSV
        THEN the status is flattened into "status.<field>" columns (blank when there are no updates) with no nested "status" column
        """
        response = test_client.get(
            "/api/v2/submissions", headers={"Accept": "text/csv"}
        )
        assert response.status_code == HTTPStatus.OK
        reader = csv.DictReader(StringIO(response.get_data(as_text=True)))

        assert "status" not in reader.fieldnames
        assert {f"status.{field}" for field in STATUS_DISPLAY_FIELDS} <= set(
            reader.fieldnames
        )

        rows = {int(row["id"]): row for row in reader}
        assert rows[SUBMISSION_WITH_UPDATES_ID]["status.internal_code"] == "resolved"
        assert rows[SUBMISSION_WITH_UPDATES_ID]["status.label"] == "Resolved"
        assert rows[SUBMISSION_WITH_UPDATES_ID]["status.code"] == "resolved_success"
        assert rows[SUBMISSION_WITH_UPDATES_ID]["status.hide_by_default"] == "False"
        for field in STATUS_DISPLAY_FIELDS:
            assert rows[SUBMISSION_WITHOUT_UPDATES_ID][f"status.{field}"] == ""


class TestSubmissionVersion:
    """Tests for the version field on GET /api/v2/submissions and GET /api/v2/submissions/{submission_id}"""

    @staticmethod
    def _get_versions(test_client, submission_id) -> tuple[int, int]:
        """Return the submission's version from the single and list endpoints."""
        single = test_client.get(f"/api/v2/submissions/{submission_id}").json
        listed = test_client.get("/api/v2/submissions?limit=1000").json
        (from_list,) = [s for s in listed["submissions"] if s["id"] == submission_id]
        return single["version"], from_list["version"]

    @pytest.mark.uses_db
    def test_version_increments_after_patch(
        self, test_client, token_auth_headers_admin, dummy_submission
    ):
        """
        GIVEN a newly created submission
        WHEN it is patched once
        THEN its version is 1 before the patch and 2 after, in both the single submission and list responses
        """
        response_create = test_client.post(
            "/api/v2/submissions",
            json=dummy_submission,
            headers=token_auth_headers_admin,
        )
        assert response_create.status_code == HTTPStatus.CREATED
        submission_id = response_create.json["submission_id"]

        assert self._get_versions(test_client, submission_id) == (1, 1)

        response_patch = test_client.patch(
            f"/api/v2/submissions/{submission_id}",
            json={"comments": "version test"},
            headers=token_auth_headers_admin,
        )
        assert response_patch.status_code == HTTPStatus.OK

        assert self._get_versions(test_client, submission_id) == (2, 2)


# QUERY COUNTS
# ------------


def _add_submissions_with_updates(
    n: int, status_updates_each: int = 2, comments_each: int = 1
) -> list[int]:
    """Create n submissions, alternating between the two seeded users, each with the given number of status updates and comments. Requires an active app context. Returns the new submission ids."""
    users = db.session.scalars(
        db.select(User).where(
            User.email.in_([admin_user["email"], non_admin_user["email"]])
        )
    ).all()
    statuses = db.session.scalars(
        db.select(BikeParkingStatus).where(
            BikeParkingStatus.internal_code.in_(["new_report", "resolved"])
        )
    ).all()
    past = datetime.now(UTC) - timedelta(days=1)
    submissions = []
    for i in range(n):
        user = users[i % len(users)]
        submission = Submission(
            43.65,
            -79.38,
            [IssueType.FULL],
            ParkingDuration.MINUTES,
            past,
            f"query count {i}",
            user.id,
        )
        submissions.append(submission)
        for j in range(status_updates_each):
            db.session.add(
                SubmissionStatusUpdate(
                    submissions=[submission],
                    user_id=user.id,
                    status=statuses[j % len(statuses)],
                    effective_datetime=past + timedelta(minutes=j),
                )
            )
        for _ in range(comments_each):
            db.session.add(
                SubmissionComment(
                    submissions=[submission], user_id=user.id, comments="comment"
                )
            )
    db.session.add_all(submissions)
    db.session.commit()
    return [s.id for s in submissions]


class TestSubmissionQueryCounts:
    """Guards against N+1 queries: the number of SQL statements per request should not grow with the number of submissions or updates."""

    @pytest.mark.uses_db
    @pytest.mark.parametrize(
        "accept, expected_queries",
        [
            # count, page of submissions with joined user, selectin current status (with joined status and user)
            pytest.param("application/json", 3, id="json"),
            # all submissions with joined user, selectin current status
            pytest.param("application/geo+json", 2, id="geojson"),
            pytest.param("text/csv", 2, id="csv"),
        ],
    )
    def test_list_query_count_is_constant(
        self, flask_app, test_client, clean_db, query_counter, accept, expected_queries
    ):
        """
        GIVEN 2 and then 10 additional submissions, each with a user, status updates, and a comment
        WHEN GET '/api/v2/submissions' is requested in JSON, GeoJSON, or CSV format
        THEN the same fixed number of queries is executed for both dataset sizes
        """
        headers = {"Accept": accept}

        with flask_app.app_context():
            _add_submissions_with_updates(2)
        with query_counter.count():
            response_small = test_client.get("/api/v2/submissions", headers=headers)
        small_count = len(query_counter)

        with flask_app.app_context():
            _add_submissions_with_updates(8)
        with query_counter.count():
            response_large = test_client.get("/api/v2/submissions", headers=headers)
        large_count = len(query_counter)

        assert response_small.status_code == HTTPStatus.OK
        assert response_large.status_code == HTTPStatus.OK
        assert len(response_large.get_data()) > len(response_small.get_data())
        assert small_count == large_count == expected_queries, query_counter.statements

    @pytest.mark.uses_db
    @pytest.mark.parametrize(
        "auth_fixture",
        [None, "token_auth_headers_admin"],
        ids=["anonymous", "moderator"],
    )
    def test_single_query_count_is_constant(
        self, request, flask_app, test_client, clean_db, query_counter, auth_fixture
    ):
        """
        GIVEN a submission with 2 status updates and 1 comment, and another with 10 status updates and 5 comments
        GIVEN an anonymous user or a moderator
        WHEN GET '/api/v2/submissions/{submission_id}' is requested for each
        THEN the same fixed number of queries is executed for both
        """
        headers = request.getfixturevalue(auth_fixture) if auth_fixture else {}
        with flask_app.app_context():
            (few_id,) = _add_submissions_with_updates(1, 2, 1)
            (many_id,) = _add_submissions_with_updates(1, 10, 5)

        counts = {}
        for submission_id, n_updates, n_comments in ((few_id, 2, 1), (many_id, 10, 5)):
            with query_counter.count():
                response = test_client.get(
                    f"/api/v2/submissions/{submission_id}", headers=headers
                )
            assert response.status_code == HTTPStatus.OK
            status_updates = [
                u for u in response.json["updates"] if u["type"] == "status_update"
            ]
            comment_updates = [
                u for u in response.json["updates"] if u["type"] == "comment"
            ]
            assert len(status_updates) == n_updates
            assert len(comment_updates) == n_comments
            assert all(u["user"] for u in status_updates)
            assert all(c["user"] for c in comment_updates)
            counts[submission_id] = len(query_counter)

        assert counts[few_id] == counts[many_id], query_counter.statements
