from flask_wtf import FlaskForm
from sqlalchemy import func, select
from wtforms import (
    BooleanField,
    PasswordField,
    SelectChoice,
    SelectField,
    SelectMultipleField,
    StringField,
    SubmitField,
    widgets,
)
from wtforms.validators import (
    DataRequired,
    Email,
    EqualTo,
    Length,
    Optional,
    Regexp,
    ValidationError,
)

from app.extensions import db
from app.models import User


class UserForm(FlaskForm):
    username = StringField(
        "Username",
        validators=[
            DataRequired(),
            Length(min=3, max=80),
            Regexp(
                r"^[A-Za-z0-9_.-]+$",
                message="Use letters, numbers, dots, underscores, or hyphens.",
            ),
        ],
    )
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=255)])
    full_name = StringField("Full name", validators=[DataRequired(), Length(max=160)])
    phone = StringField("Phone", validators=[Optional(), Length(max=32)])
    locale = SelectField(
        "Language",
        choices=[SelectChoice("bn", "বাংলা"), SelectChoice("en", "English")],
        validators=[DataRequired()],
    )
    roles = SelectMultipleField(
        "Roles",
        coerce=int,
        widget=widgets.ListWidget(prefix_label=False),
        option_widget=widgets.CheckboxInput(),
    )
    is_active = BooleanField("Active", default=True)
    is_superadmin = BooleanField("Super admin")
    password = PasswordField("Password", validators=[Optional(), Length(min=8, max=128)])
    confirm_password = PasswordField(
        "Confirm password",
        validators=[
            Optional(),
            EqualTo("password", message="Passwords must match."),
        ],
    )
    submit = SubmitField("Save user")

    def __init__(self, *args, user: User | None = None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        if user is not None and not self.is_submitted():
            self.roles.data = [role.id for role in user.roles if role.name != "super_admin"]
            self.is_superadmin.data = user.is_superadmin

    def validate_username(self, field):
        username = field.data.strip().lower()
        stmt = select(User).where(func.lower(User.username) == username)
        if self.user is not None:
            stmt = stmt.where(User.id != self.user.id)
        if db.session.scalar(stmt) is not None:
            raise ValidationError("Username is already taken.")

    def validate_email(self, field):
        email = field.data.strip().lower()
        stmt = select(User).where(func.lower(User.email) == email)
        if self.user is not None:
            stmt = stmt.where(User.id != self.user.id)
        if db.session.scalar(stmt) is not None:
            raise ValidationError("Email is already registered.")

    def validate(self, extra_validators=None):
        if not super().validate(extra_validators=extra_validators):
            return False
        if self.user is None and not self.password.data:
            self.password.errors.append("Password is required for a new user.")
            return False
        return True
