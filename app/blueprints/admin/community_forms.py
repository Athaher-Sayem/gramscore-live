from __future__ import annotations

from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField
from wtforms import (
    BooleanField,
    IntegerField,
    SelectChoice,
    SelectField,
    SelectMultipleField,
    StringField,
    SubmitField,
    TextAreaField,
    widgets,
)
from wtforms.validators import (
    DataRequired,
    Email,
    InputRequired,
    Length,
    NumberRange,
    Optional,
    Regexp,
)

from app.models.location import LOCATION_TYPES
from app.models.player import AGE_CATEGORIES, GENDERS
from app.models.sport import PARTICIPANT_TYPES
from app.models.venue import VENUE_TYPES

IMAGE_EXTENSIONS = ["jpg", "jpeg", "png", "webp"]


def optional_int(value):
    if value in (None, "", "None", "0"):
        return None
    return int(value)


def select_choices(items, blank_label: str | None = None):
    choices = []
    if blank_label is not None:
        choices.append(SelectChoice("", blank_label))
    choices.extend(SelectChoice(str(value), label) for value, label in items)
    return choices


def checkbox_multiple():
    return SelectMultipleField(
        widget=widgets.ListWidget(prefix_label=False),
        option_widget=widgets.CheckboxInput(),
        coerce=int,
    )


class LocationForm(FlaskForm):
    name = StringField("Name", validators=[DataRequired(), Length(max=160)])
    name_bn = StringField("Bengali name", validators=[Optional(), Length(max=160)])
    location_type = SelectField(
        "Type",
        choices=[SelectChoice(value, value.title()) for value in LOCATION_TYPES],
        validators=[DataRequired()],
    )
    parent_id = SelectField(
        "Parent location", coerce=optional_int, choices=[], validators=[Optional()]
    )
    code = StringField("Code", validators=[Optional(), Length(max=32)])
    is_active = BooleanField("Active", default=True)
    submit = SubmitField("Save location")


class VenueForm(FlaskForm):
    name = StringField("Venue name", validators=[DataRequired(), Length(max=160)])
    venue_type = SelectField(
        "Venue type",
        choices=[SelectChoice(value, value.title()) for value in VENUE_TYPES],
        validators=[DataRequired()],
    )
    location_id = SelectField(
        "Location", coerce=optional_int, choices=[], validators=[InputRequired()]
    )
    address = StringField("Address", validators=[Optional(), Length(max=255)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=1000)])
    football_fields = IntegerField(
        "Football fields", default=0, validators=[Optional(), NumberRange(0, 50)]
    )
    cricket_grounds = IntegerField(
        "Cricket grounds", default=0, validators=[Optional(), NumberRange(0, 50)]
    )
    badminton_courts = IntegerField(
        "Badminton courts", default=0, validators=[Optional(), NumberRange(0, 50)]
    )
    sport_ids = checkbox_multiple()
    photo = FileField("Photograph", validators=[Optional(), FileAllowed(IMAGE_EXTENSIONS)])
    is_active = BooleanField("Active", default=True)
    submit = SubmitField("Save venue")


class SportForm(FlaskForm):
    name = StringField("Name", validators=[DataRequired(), Length(max=80)])
    name_bn = StringField("Bengali name", validators=[Optional(), Length(max=80)])
    sort_order = IntegerField("Sort order", default=0, validators=[Optional()])
    is_active = BooleanField("Active", default=True)
    submit = SubmitField("Save sport")


class CategoryForm(FlaskForm):
    sport_id = SelectField("Sport", coerce=optional_int, choices=[], validators=[InputRequired()])
    name = StringField("Name", validators=[DataRequired(), Length(max=120)])
    name_bn = StringField("Bengali name", validators=[Optional(), Length(max=120)])
    participant_type = SelectField(
        "Participant type",
        choices=[SelectChoice(value, value.title()) for value in PARTICIPANT_TYPES],
        validators=[DataRequired()],
    )
    default_players_per_side = IntegerField(
        "Players per side",
        default=1,
        validators=[DataRequired(), NumberRange(min=1, max=30)],
    )
    sort_order = IntegerField("Sort order", default=0, validators=[Optional()])
    is_active = BooleanField("Active", default=True)
    submit = SubmitField("Save category")


class TeamForm(FlaskForm):
    name = StringField("Team name", validators=[DataRequired(), Length(max=160)])
    short_name = StringField("Short name", validators=[Optional(), Length(max=40)])
    sport_id = SelectField("Sport", coerce=optional_int, choices=[], validators=[InputRequired()])
    home_location_id = SelectField(
        "Home location", coerce=optional_int, choices=[], validators=[Optional()]
    )
    founded_year = IntegerField(
        "Founded year", validators=[Optional(), NumberRange(min=1800, max=2100)]
    )
    manager_id = SelectField(
        "Team manager", coerce=optional_int, choices=[], validators=[Optional()]
    )
    coach_name = StringField("Coach", validators=[Optional(), Length(max=160)])
    color_primary = StringField(
        "Primary color",
        validators=[Optional(), Regexp(r"^#[0-9a-fA-F]{6}$", message="Use #RRGGBB.")],
    )
    color_secondary = StringField(
        "Secondary color",
        validators=[Optional(), Regexp(r"^#[0-9a-fA-F]{6}$", message="Use #RRGGBB.")],
    )
    contact_phone = StringField("Contact phone", validators=[Optional(), Length(max=32)])
    contact_email = StringField("Contact email", validators=[Optional(), Email(), Length(max=255)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=1000)])
    logo = FileField("Team logo", validators=[Optional(), FileAllowed(IMAGE_EXTENSIONS)])
    is_active = BooleanField("Active", default=True)
    submit = SubmitField("Save team")


class PlayerForm(FlaskForm):
    full_name = StringField("Full name", validators=[DataRequired(), Length(max=160)])
    display_name = StringField("Display name", validators=[Optional(), Length(max=160)])
    nickname = StringField("Nickname", validators=[Optional(), Length(max=80)])
    primary_location_id = SelectField(
        "Home locality", coerce=optional_int, choices=[], validators=[Optional()]
    )
    primary_sport_id = SelectField(
        "Primary sport", coerce=optional_int, choices=[], validators=[Optional()]
    )
    position = StringField("Position or role", validators=[Optional(), Length(max=80)])
    gender = SelectField(
        "Gender",
        choices=[SelectChoice("", "— Not specified —")]
        + [SelectChoice(value, value.replace("_", " ").title()) for value in GENDERS],
        validators=[Optional()],
    )
    age_category = SelectField(
        "Age category",
        choices=[SelectChoice("", "— Not specified —")]
        + [SelectChoice(value, value) for value in AGE_CATEGORIES],
        validators=[Optional()],
    )
    biography = TextAreaField("Biography", validators=[Optional(), Length(max=2000)])
    contact_phone = StringField("Contact phone", validators=[Optional(), Length(max=32)])
    contact_email = StringField("Contact email", validators=[Optional(), Email(), Length(max=255)])
    photo = FileField("Profile photo", validators=[Optional(), FileAllowed(IMAGE_EXTENSIONS)])
    is_public = BooleanField("Public profile", default=True)
    is_active = BooleanField("Active", default=True)
    submit = SubmitField("Save player")


class MembershipForm(FlaskForm):
    player_id = SelectField("Player", coerce=optional_int, choices=[], validators=[Optional()])
    jersey_number = IntegerField(
        "Jersey number", validators=[Optional(), NumberRange(min=0, max=99)]
    )
    position = StringField("Position", validators=[Optional(), Length(max=80)])
    is_captain = BooleanField("Captain")
    is_vice_captain = BooleanField("Vice-captain")
    is_active = BooleanField("Active", default=True)
    submit = SubmitField("Save roster member")


class PairForm(FlaskForm):
    name = StringField("Pair name", validators=[Optional(), Length(max=160)])
    player_a_id = SelectField(
        "Player A", coerce=optional_int, choices=[], validators=[InputRequired()]
    )
    player_b_id = SelectField(
        "Player B", coerce=optional_int, choices=[], validators=[InputRequired()]
    )
    status = SelectField(
        "Status",
        choices=[
            SelectChoice("active", "Active"),
            SelectChoice("inactive", "Inactive"),
            SelectChoice("withdrawn", "Withdrawn"),
        ],
        validators=[DataRequired()],
    )
    is_active = BooleanField("Active", default=True)
    submit = SubmitField("Save pair")
