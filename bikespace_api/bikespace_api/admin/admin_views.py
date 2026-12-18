import uuid

from flask import abort, redirect, request, url_for
from flask_admin.contrib.sqla import ModelView
from flask_security import current_user
from flask_security.utils import hash_password
from wtforms import PasswordField
from wtforms.validators import Optional

from bikespace_api.admin.roles import ApplicationRoles


class AdminRolesModelView(ModelView):
    column_display_pk = True

    def is_accessible(self):
        if not current_user:
            return False
        return (
            current_user.is_active
            and current_user.is_authenticated
            and current_user.has_role(ApplicationRoles.SUPERUSER)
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


class AdminUsersModelView(ModelView):
    column_hide_backrefs = False
    column_list = (
        "username",
        "first_name",
        "last_name",
        "email",
        "active",
        "roles",
    )
    column_labels = {
        "username": "Username",
        "first_name": "First Name",
        "last_name": "Last Name",
        "email": "Email",
        "active": "Active",
        "roles": "Roles",
    }
    form_excluded_columns = "fs_uniquifier"

    form_overrides = {"password": PasswordField}
    form_args = {"password": {"validators": [Optional()]}}

    def is_accessible(self):
        if not current_user:
            return False
        return (
            current_user.is_active
            and current_user.is_authenticated
            and current_user.has_role(ApplicationRoles.SUPERUSER)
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

    def edit_form(self, obj=None):
        # Flask-Admin auto-appends InputRequired for NOT NULL columns, setting
        # flags.required=True which renders <input required> in the browser.
        # Clear it here so admins can update other fields without re-entering a password.
        form = super().edit_form(obj)
        form.password.flags.required = False  # ty: ignore[missing-attribute]
        return form

    def update_model(self, form, model):
        self._original_password = model.password
        return super().update_model(form, model)

    def on_model_change(self, form, model, is_created):
        if is_created:
            model.password = hash_password(form.password.data)
            model.fs_uniquifier = uuid.uuid4().hex
        else:
            if form.password.data:
                model.password = hash_password(form.password.data)
            else:
                # populate_obj already cleared model.password; restore original hash
                model.password = self._original_password
