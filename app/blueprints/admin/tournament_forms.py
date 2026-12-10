from __future__ import annotations

from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField
from wtforms import (
    BooleanField,
    DateField,
    DateTimeLocalField,
    DecimalField,
    HiddenField,
    IntegerField,
    SelectChoice,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import (
    DataRequired,
    InputRequired,
    Length,
    NumberRange,
    Optional,
)

from app.blueprints.admin.community_forms import (
    IMAGE_EXTENSIONS,
    optional_int,
)
from app.models.match import MATCH_STATUSES
from app.models.tournament import (
    ENTRY_STATUSES,
    STAFF_ROLES,
    TOURNAMENT_FORMATS,
    TOURNAMENT_STATUSES,
)


class TournamentForm(FlaskForm):
    name = StringField("Tournament name", validators=[DataRequired(), Length(max=180)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=2000)])
    sport_id = SelectField("Sport", coerce=optional_int, choices=[], validators=[InputRequired()])
    category_id = SelectField(
        "Category", coerce=optional_int, choices=[], validators=[InputRequired()]
    )
    location_id = SelectField(
        "Location", coerce=optional_int, choices=[], validators=[InputRequired()]
    )
    venue_id = SelectField("Venue", coerce=optional_int, choices=[], validators=[Optional()])
    ruleset_id = SelectField(
        "Ruleset", coerce=optional_int, choices=[], validators=[InputRequired()]
    )
    start_date = DateField("Start date", format="%Y-%m-%d", validators=[InputRequired()])
    end_date = DateField("End date", format="%Y-%m-%d", validators=[InputRequired()])
    registration_deadline = DateField(
        "Registration deadline", format="%Y-%m-%d", validators=[Optional()]
    )
    registration_fee = DecimalField(
        "Registration fee",
        places=2,
        validators=[Optional(), NumberRange(min=0)],
    )
    prize_info = TextAreaField("Prize information", validators=[Optional(), Length(max=1000)])
    format = SelectField(
        "Format",
        choices=[
            SelectChoice(value, value.replace("_", " ").title()) for value in TOURNAMENT_FORMATS
        ],
        validators=[DataRequired()],
    )
    status = SelectField(
        "Status",
        choices=[
            SelectChoice(value, value.replace("_", " ").title()) for value in TOURNAMENT_STATUSES
        ],
        validators=[DataRequired()],
    )
    max_entries = IntegerField(
        "Maximum entries", validators=[Optional(), NumberRange(min=2, max=256)]
    )
    image = FileField("Tournament image", validators=[Optional(), FileAllowed(IMAGE_EXTENSIONS)])
    submit = SubmitField("Save tournament")


class EntryForm(FlaskForm):
    entry_type = HiddenField()
    participant_id = SelectField(
        "Participant", coerce=optional_int, choices=[], validators=[InputRequired()]
    )
    seed = IntegerField("Seed", validators=[Optional(), NumberRange(min=1, max=256)])
    status = SelectField(
        "Status",
        choices=[
            SelectChoice(value, value.title()) for value in ENTRY_STATUSES if value != "eliminated"
        ],
        validators=[DataRequired()],
    )
    notes = TextAreaField("Notes", validators=[Optional(), Length(max=500)])
    submit = SubmitField("Add entry")


class StaffForm(FlaskForm):
    user_id = SelectField("User", coerce=optional_int, choices=[], validators=[InputRequired()])
    role = SelectField(
        "Role",
        choices=[SelectChoice(value, value.title()) for value in STAFF_ROLES],
        validators=[DataRequired()],
    )
    submit = SubmitField("Assign staff")


class StatusForm(FlaskForm):
    status = SelectField("New status", choices=[], validators=[DataRequired()])
    submit = SubmitField("Change status")


class FixtureForm(FlaskForm):
    scheduled_at = DateTimeLocalField(
        "Kick-off", format="%Y-%m-%dT%H:%M", validators=[InputRequired()]
    )
    side_a_entry_id = SelectField(
        "Side A", coerce=optional_int, choices=[], validators=[InputRequired()]
    )
    side_b_entry_id = SelectField(
        "Side B", coerce=optional_int, choices=[], validators=[InputRequired()]
    )
    venue_id = SelectField("Venue", coerce=optional_int, choices=[], validators=[Optional()])
    scorer_id = SelectField("Scorer", coerce=optional_int, choices=[], validators=[Optional()])
    official_id = SelectField(
        "Match official", coerce=optional_int, choices=[], validators=[Optional()]
    )
    round_name = StringField("Round", validators=[Optional(), Length(max=80)])
    group_name = StringField("Group", validators=[Optional(), Length(max=80)])
    stage = StringField("Stage", validators=[Optional(), Length(max=80)])
    status = SelectField(
        "Status",
        choices=[SelectChoice(value, value.title()) for value in MATCH_STATUSES],
        validators=[DataRequired()],
    )
    submit = SubmitField("Create fixture")


class MatchForm(FlaskForm):
    scheduled_at = DateTimeLocalField(
        "Kick-off", format="%Y-%m-%dT%H:%M", validators=[InputRequired()]
    )
    status = SelectField(
        "Status",
        choices=[SelectChoice(value, value.title()) for value in MATCH_STATUSES],
        validators=[DataRequired()],
    )
    side_a_entry_id = SelectField(
        "Side A entry", coerce=optional_int, choices=[], validators=[Optional()]
    )
    side_b_entry_id = SelectField(
        "Side B entry", coerce=optional_int, choices=[], validators=[Optional()]
    )
    side_a_label = StringField("Side A label", validators=[Optional(), Length(max=200)])
    side_b_label = StringField("Side B label", validators=[Optional(), Length(max=200)])
    venue_id = SelectField("Venue", coerce=optional_int, choices=[], validators=[Optional()])
    scorer_id = SelectField("Scorer", coerce=optional_int, choices=[], validators=[Optional()])
    official_id = SelectField(
        "Match official", coerce=optional_int, choices=[], validators=[Optional()]
    )
    round_name = StringField("Round", validators=[Optional(), Length(max=80)])
    group_name = StringField("Group", validators=[Optional(), Length(max=80)])
    stage = StringField("Stage", validators=[Optional(), Length(max=80)])
    winner_side = SelectField(
        "Winner",
        choices=[
            SelectChoice("", "— No winner —"),
            SelectChoice("A", "Side A"),
            SelectChoice("B", "Side B"),
        ],
        validators=[Optional()],
    )
    result_summary = TextAreaField("Result summary", validators=[Optional(), Length(max=2000)])
    submit = SubmitField("Save match")


class RulesetForm(FlaskForm):
    sport_id = SelectField("Sport", coerce=optional_int, choices=[], validators=[InputRequired()])
    name = StringField("Name", validators=[DataRequired(), Length(max=120)])
    version = IntegerField(
        "Version", default=1, validators=[InputRequired(), NumberRange(min=1, max=999)]
    )
    config_json = TextAreaField("Rules JSON", validators=[DataRequired(), Length(max=20000)])
    is_default = BooleanField("Default for this sport")
    submit = SubmitField("Save ruleset")
