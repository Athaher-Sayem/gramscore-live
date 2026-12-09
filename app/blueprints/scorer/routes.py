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

from app.blueprints.scorer.forms import (
    FootballLineupForm,
    lineup_choices,
    optional_choices,
)
from app.extensions import db
from app.models import Match
from app.services.football_scoring import (
    can_score_match,
    lineups_for_match,
    player_choices_for_side,
    save_lineups,
    state_payload,
)

scorer_bp = Blueprint("scorer", __name__, url_prefix="/scorer")


def _football_match(match_id: int) -> Match:
    match = db.session.get(Match, match_id)
    if match is None or match.sport.code != "football":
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


@scorer_bp.get("/matches/<int:match_id>")
@login_required
def console(match_id: int):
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
