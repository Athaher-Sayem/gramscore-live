from __future__ import annotations

from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    render_template,
    url_for,
)
from flask_babel import gettext as _
from flask_login import current_user, login_required

from app.blueprints.admin.community_forms import select_choices
from app.blueprints.scorer.forms import (
    BadmintonSetupForm,
    CricketSecondInningsForm,
    CricketSetupForm,
    FootballLineupForm,
    lineup_choices,
    optional_choices,
)
from app.extensions import db
from app.models import Match
from app.services import badminton_scoring, cricket_scoring
from app.services.football_scoring import (
    lineups_for_match,
    player_choices_for_side,
    save_lineups,
    state_payload,
)
from app.services.scoring.access import can_score_match, matches_to_score

scorer_bp = Blueprint("scorer", __name__, url_prefix="/scorer")


def _football_match(match_id: int) -> Match:
    match = db.session.get(Match, match_id)
    if match is None or match.sport.code != "football":
        abort(404)
    if not can_score_match(current_user, match):
        abort(403)
    return match


def _cricket_match(match_id: int) -> Match:
    match = db.session.get(Match, match_id)
    if match is None or match.sport.code != "cricket":
        abort(404)
    if not can_score_match(current_user, match):
        abort(403)
    return match


def _badminton_match(match_id: int) -> Match:
    match = db.session.get(Match, match_id)
    if match is None or match.sport.code != "badminton":
        abort(404)
    if not can_score_match(current_user, match):
        abort(403)
    return match


def _set_lineup_choices(form: FootballLineupForm, match: Match) -> None:
    for side, prefix in (("A", "side_a"), ("B", "side_b")):
        players = player_choices_for_side(match, side)
        choices = lineup_choices(players)
        getattr(form, f"{prefix}_starters").choices = choices
        getattr(form, f"{prefix}_substitutes").choices = choices
        getattr(form, f"{prefix}_captain").choices = optional_choices(players)
        getattr(form, f"{prefix}_goalkeeper").choices = optional_choices(players)


@scorer_bp.get("/")
@login_required
def my_matches():
    matches = matches_to_score(current_user)
    return render_template(
        "scorer/my_matches.html",
        groups=[
            (_("Live now"), [m for m in matches if m.status in ("live", "paused", "interval")]),
            (_("Coming up"), [m for m in matches if m.status in ("scheduled", "ready")]),
            (_("Finished today"), [m for m in matches if m.status == "completed"]),
        ],
    )


@scorer_bp.get("/matches/<int:match_id>")
@login_required
def console(match_id: int):
    match = db.session.get(Match, match_id)
    if match is None:
        abort(404)
    if match.sport.code == "cricket":
        return redirect(url_for("scorer.cricket_console", match_id=match.id))
    if match.sport.code == "badminton":
        return redirect(url_for("scorer.badminton_console", match_id=match.id))
    match = _football_match(match_id)
    state = state_payload(match)
    db.session.commit()
    return render_template(
        "scorer/football.html",
        match=match,
        state=state,
        state_url=url_for("football_api.state", match_id=match.id),
        events_url=url_for("football_api.events", match_id=match.id),
        undo_url=url_for("football_api.undo", match_id=match.id),
        lineups_url=url_for("scorer.lineups", match_id=match.id),
    )


@scorer_bp.route("/matches/<int:match_id>/lineups", methods=["GET", "POST"])
@login_required
def lineups(match_id: int):
    match = _football_match(match_id)
    form = FootballLineupForm()
    _set_lineup_choices(form, match)

    if not form.is_submitted():
        existing = lineups_for_match(match)
        for side, prefix in (("A", "side_a"), ("B", "side_b")):
            side_rows = [row for row in existing if row.side == side]
            getattr(form, f"{prefix}_starters").data = [
                row.player_id for row in side_rows if row.is_starter
            ]
            getattr(form, f"{prefix}_substitutes").data = [
                row.player_id for row in side_rows if not row.is_starter
            ]
            captain = next((row for row in side_rows if row.is_captain), None)
            goalkeeper = next((row for row in side_rows if row.is_goalkeeper), None)
            getattr(form, f"{prefix}_captain").data = captain.player_id if captain else None
            getattr(form, f"{prefix}_goalkeeper").data = (
                goalkeeper.player_id if goalkeeper else None
            )

    if form.validate_on_submit():
        try:
            save_lineups(
                match,
                side="A",
                starters=form.side_a_starters.data,
                substitutes=form.side_a_substitutes.data,
                captain_id=form.side_a_captain.data,
                goalkeeper_id=form.side_a_goalkeeper.data,
            )
            save_lineups(
                match,
                side="B",
                starters=form.side_b_starters.data,
                substitutes=form.side_b_substitutes.data,
                captain_id=form.side_b_captain.data,
                goalkeeper_id=form.side_b_goalkeeper.data,
            )
        except ValueError as error:
            db.session.rollback()
            flash(str(error), "danger")
        else:
            db.session.commit()
            flash(_("Lineups saved."), "success")
            return redirect(url_for("scorer.console", match_id=match.id))

    return render_template("scorer/lineups.html", match=match, form=form)


@scorer_bp.get("/cricket/matches/<int:match_id>")
@login_required
def cricket_console(match_id: int):
    match = _cricket_match(match_id)
    state = cricket_scoring.state_payload(match)
    db.session.commit()
    return render_template(
        "scorer/cricket.html",
        match=match,
        state=state,
        state_url=url_for("cricket_api.state", match_id=match.id),
        deliveries_url=url_for("cricket_api.deliveries", match_id=match.id),
        undo_url=url_for("cricket_api.undo", match_id=match.id),
        setup_url=url_for("scorer.cricket_setup", match_id=match.id),
        innings_setup_url=url_for("scorer.cricket_innings_setup", match_id=match.id),
    )


@scorer_bp.route("/cricket/matches/<int:match_id>/setup", methods=["GET", "POST"])
@login_required
def cricket_setup(match_id: int):
    match = _cricket_match(match_id)
    current_state = cricket_scoring.get_or_create_state(match)
    if current_state.status != "setup":
        flash(_("The match setup has already been completed."), "danger")
        return redirect(url_for("scorer.cricket_console", match_id=match.id))

    form = CricketSetupForm()
    players_a = cricket_scoring.player_choices_for_side(match, "A")
    players_b = cricket_scoring.player_choices_for_side(match, "B")
    form.side_a_players.choices = select_choices(players_a)
    form.side_b_players.choices = select_choices(players_b)
    opening_choices = [(player_id, f"A — {name}") for player_id, name in players_a] + [
        (player_id, f"B — {name}") for player_id, name in players_b
    ]
    form.opening_striker_id.choices = select_choices(opening_choices)
    form.opening_non_striker_id.choices = select_choices(opening_choices)
    form.opening_bowler_id.choices = select_choices(opening_choices)

    if form.validate_on_submit():
        try:
            cricket_scoring.setup_match(
                match,
                side_a_players=form.side_a_players.data,
                side_b_players=form.side_b_players.data,
                toss_winner_side=form.toss_winner_side.data,
                toss_decision=form.toss_decision.data,
                opening_striker_id=form.opening_striker_id.data,
                opening_non_striker_id=form.opening_non_striker_id.data,
                opening_bowler_id=form.opening_bowler_id.data,
            )
        except ValueError as error:
            db.session.rollback()
            flash(str(error), "danger")
        else:
            db.session.commit()
            flash(_("Cricket match started."), "success")
            return redirect(url_for("scorer.cricket_console", match_id=match.id))

    return render_template("scorer/cricket_setup.html", match=match, form=form)


@scorer_bp.route("/cricket/matches/<int:match_id>/innings/setup", methods=["GET", "POST"])
@login_required
def cricket_innings_setup(match_id: int):
    match = _cricket_match(match_id)
    state = cricket_scoring.get_or_create_state(match)
    innings = state.current_innings
    if innings is None or innings.status != "pending_setup":
        flash(_("The second innings is not waiting for setup."), "danger")
        return redirect(url_for("scorer.cricket_console", match_id=match.id))

    form = CricketSecondInningsForm()
    batting = [
        (row.player_id, row.player.display_name)
        for row in cricket_scoring.lineups_for_match(match, innings.batting_side)
    ]
    bowling = [
        (row.player_id, row.player.display_name)
        for row in cricket_scoring.lineups_for_match(match, innings.bowling_side)
    ]
    form.opening_striker_id.choices = select_choices(batting)
    form.opening_non_striker_id.choices = select_choices(batting)
    form.opening_bowler_id.choices = select_choices(bowling)

    if form.validate_on_submit():
        try:
            cricket_scoring.setup_second_innings(
                match,
                opening_striker_id=form.opening_striker_id.data,
                opening_non_striker_id=form.opening_non_striker_id.data,
                opening_bowler_id=form.opening_bowler_id.data,
            )
        except ValueError as error:
            db.session.rollback()
            flash(str(error), "danger")
        else:
            db.session.commit()
            flash(_("Second innings started."), "success")
            return redirect(url_for("scorer.cricket_console", match_id=match.id))

    return render_template(
        "scorer/cricket_innings_setup.html",
        match=match,
        innings=innings,
        form=form,
    )


@scorer_bp.get("/badminton/matches/<int:match_id>")
@login_required
def badminton_console(match_id: int):
    match = _badminton_match(match_id)
    state = badminton_scoring.state_payload(match)
    db.session.commit()
    return render_template(
        "scorer/badminton.html",
        match=match,
        state=state,
        state_url=url_for("badminton_api.state", match_id=match.id),
        rallies_url=url_for("badminton_api.rallies", match_id=match.id),
        game_start_url=url_for("badminton_api.game_start", match_id=match.id),
        undo_url=url_for("badminton_api.undo", match_id=match.id),
        setup_url=url_for("scorer.badminton_setup", match_id=match.id),
    )


@scorer_bp.route("/badminton/matches/<int:match_id>/setup", methods=["GET", "POST"])
@login_required
def badminton_setup(match_id: int):
    match = _badminton_match(match_id)
    state = badminton_scoring.get_or_create_state(match)
    if state.status != "setup":
        flash(_("The match setup has already been completed."), "danger")
        return redirect(url_for("scorer.badminton_console", match_id=match.id))

    form = BadmintonSetupForm()
    try:
        choices = badminton_scoring.player_choices(match)
    except ValueError as error:
        flash(str(error), "danger")
        return redirect(url_for("scorer.badminton_console", match_id=match.id))
    form.first_server_player_id.choices = select_choices(choices)
    form.first_receiver_player_id.choices = select_choices(choices)

    if form.validate_on_submit():
        try:
            badminton_scoring.setup_match(
                match,
                first_server_side=form.first_server_side.data,
                first_server_player_id=form.first_server_player_id.data,
                first_receiver_player_id=form.first_receiver_player_id.data,
            )
        except ValueError as error:
            db.session.rollback()
            flash(str(error), "danger")
        else:
            db.session.commit()
            flash(_("Badminton match started."), "success")
            return redirect(url_for("scorer.badminton_console", match_id=match.id))

    return render_template("scorer/badminton_setup.html", match=match, form=form)
