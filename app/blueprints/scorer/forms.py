from __future__ import annotations

from flask_wtf import FlaskForm
from wtforms import SelectChoice, SelectField, SelectMultipleField, SubmitField, widgets
from wtforms.validators import InputRequired, Optional

from app.blueprints.admin.community_forms import optional_int, select_choices


def _multiple():
    return SelectMultipleField(
        widget=widgets.ListWidget(prefix_label=False),
        option_widget=widgets.CheckboxInput(),
        coerce=int,
        choices=[],
    )


class FootballLineupForm(FlaskForm):
    side_a_starters = _multiple()
    side_a_substitutes = _multiple()
    side_a_captain = SelectField(
        "Captain", coerce=optional_int, choices=[], validators=[Optional()]
    )
    side_a_goalkeeper = SelectField(
        "Goalkeeper", coerce=optional_int, choices=[], validators=[Optional()]
    )
    side_b_starters = _multiple()
    side_b_substitutes = _multiple()
    side_b_captain = SelectField(
        "Captain", coerce=optional_int, choices=[], validators=[Optional()]
    )
    side_b_goalkeeper = SelectField(
        "Goalkeeper", coerce=optional_int, choices=[], validators=[Optional()]
    )
    submit = SubmitField("Save lineups")


def lineup_choices(players):
    return select_choices(players)


def optional_choices(players):
    return [SelectChoice("", "— Select —")] + select_choices(players)


class CricketSetupForm(FlaskForm):
    side_a_players = _multiple()
    side_b_players = _multiple()
    toss_winner_side = SelectField(
        "Toss winner",
        choices=[SelectChoice("A", "Side A"), SelectChoice("B", "Side B")],
        validators=[InputRequired()],
    )
    toss_decision = SelectField(
        "Toss decision",
        choices=[
            SelectChoice("bat", "Bat first"),
            SelectChoice("bowl", "Bowl first"),
        ],
        validators=[InputRequired()],
    )
    opening_striker_id = SelectField(
        "Opening striker", coerce=optional_int, choices=[], validators=[InputRequired()]
    )
    opening_non_striker_id = SelectField(
        "Opening non-striker",
        coerce=optional_int,
        choices=[],
        validators=[InputRequired()],
    )
    opening_bowler_id = SelectField(
        "Opening bowler", coerce=optional_int, choices=[], validators=[InputRequired()]
    )
    submit = SubmitField("Start match")


class BadmintonSetupForm(FlaskForm):
    first_server_side = SelectField(
        "First serving side",
        choices=[SelectChoice("A", "Side A"), SelectChoice("B", "Side B")],
        validators=[InputRequired()],
    )
    first_server_player_id = SelectField(
        "First server", coerce=optional_int, choices=[], validators=[InputRequired()]
    )
    first_receiver_player_id = SelectField(
        "First receiver", coerce=optional_int, choices=[], validators=[InputRequired()]
    )
    submit = SubmitField("Start match")


class CricketSecondInningsForm(FlaskForm):
    opening_striker_id = SelectField(
        "Opening striker", coerce=optional_int, choices=[], validators=[InputRequired()]
    )
    opening_non_striker_id = SelectField(
        "Opening non-striker",
        coerce=optional_int,
        choices=[],
        validators=[InputRequired()],
    )
    opening_bowler_id = SelectField(
        "Opening bowler", coerce=optional_int, choices=[], validators=[InputRequired()]
    )
    submit = SubmitField("Start second innings")
