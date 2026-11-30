from flask import abort, redirect, request, url_for
from flask_admin.contrib.sqla import ModelView
from flask_security import current_user  # type: ignore

from bikespace_api.admin.roles import USER_CAN_MODERATE
from bikespace_api.submissions.submissions_views import DateTimeWithMicrosecondsField


class _ModeratorModelView(ModelView):
    """Base ModelView restricted to users with a moderator role (editor or superuser)."""

    def is_accessible(self):
        if not current_user:
            return False
        return (
            current_user.is_active
            and current_user.is_authenticated
            and any(current_user.has_role(role) for role in USER_CAN_MODERATE)
        )

    def _handle_view(self, name, **kwargs):
        """
        Override builtin _handle_view in order to redirect users when a view is not
        accessible.
        """
        if not self.is_accessible():
            if current_user and current_user.is_authenticated:
                # permission denied
                abort(403)
            else:
                # login
                return redirect(url_for("security.login", next=request.url))


class AdminBikeParkingStatusModelView(_ModeratorModelView):
    column_display_pk = True
    column_list = [
        "id",
        "code",
        "label",
        "internal_code",
        "description",
        "hide_by_default",
        "created_at",
        "updated_at",
    ]
    form_columns = ["code", "label", "internal_code", "description", "hide_by_default"]


_submission_update_form_overrides = {
    "effective_datetime": DateTimeWithMicrosecondsField,
    "submitted_datetime": DateTimeWithMicrosecondsField,
}

_submission_update_ajax_refs = {
    "submissions": {"fields": ["id", "comments"], "page_size": 10},
    "user": {"fields": ["username", "email"], "page_size": 10},
}


class AdminSubmissionStatusUpdateModelView(_ModeratorModelView):
    column_display_pk = True
    column_list = [
        "id",
        "status",
        "submissions",
        "user",
        "comments",
        "effective_datetime",
        "submitted_datetime",
        "moderation_status",
    ]
    column_default_sort = ("effective_datetime", True)
    column_filters = ["moderation_status", "status", "effective_datetime"]
    form_columns = [
        "status",
        "submissions",
        "user",
        "comments",
        "effective_datetime",
        "submitted_datetime",
        "moderation_status",
    ]
    form_overrides = _submission_update_form_overrides
    form_ajax_refs = _submission_update_ajax_refs


class AdminSubmissionCommentModelView(_ModeratorModelView):
    column_display_pk = True
    column_list = [
        "id",
        "submissions",
        "user",
        "comments",
        "visibility",
        "effective_datetime",
        "submitted_datetime",
        "moderation_status",
    ]
    column_default_sort = ("effective_datetime", True)
    column_filters = ["moderation_status", "visibility", "effective_datetime"]
    form_columns = [
        "submissions",
        "user",
        "comments",
        "visibility",
        "effective_datetime",
        "submitted_datetime",
        "moderation_status",
    ]
    form_overrides = _submission_update_form_overrides
    form_ajax_refs = _submission_update_ajax_refs
