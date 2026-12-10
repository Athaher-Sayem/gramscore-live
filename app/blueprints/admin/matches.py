from __future__ import annotations

from zoneinfo import ZoneInfo

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_babel import gettext as _
from flask_login import current_user, login_required
from sqlalchemy import select

from app.blueprints.admin.community_forms import select_choices
from app.blueprints.admin.tournament_forms import MatchForm
from app.extensions import db
from app.models import Match, Tournament
from app.models.match import MATCH_STATUSES
from app.services.audit import record_audit
from app.services.fixtures import (
    list_matches,
    match_snapshot,
    official_choices,
    scorer_choices,
    update_match,
)
from app.services.sports import sport_choices
from app.services.tournaments import entry_choices
from app.services.venues import venue_choices
from app.utils.auth import roles_required

matches_bp = Blueprint("admin_matches", __name__, url_prefix="/admin/matches")


def _set_match_choices(form: MatchForm, match: Match) -> None:
    if match.tournament:
        form.side_a_entry_id.choices = select_choices(
            entry_choices(match.tournament), "— No entry —"
        )
        form.side_b_entry_id.choices = select_choices(
            entry_choices(match.tournament), "— No entry —"
        )
    form.venue_id.choices = select_choices(venue_choices(), "— No venue —")
    form.scorer_id.choices = select_choices(scorer_choices(), "— No scorer —")
    form.official_id.choices = select_choices(official_choices(match.sport.code), "— No official —")


@matches_bp.get("/")
@login_required
@roles_required("admin")
def matches():
    search = request.args.get("q", "").strip()
    tournament_id = request.args.get("tournament", type=int)
    sport_id = request.args.get("sport", type=int)
    status = request.args.get("status", "").strip()
    pagination = list_matches(
        search=search,
        tournament_id=tournament_id,
        sport_id=sport_id,
        status=status,
        page=request.args.get("page", 1, type=int),
    )
    tournaments = db.session.scalars(select(Tournament).order_by(Tournament.name)).all()
    return render_template(
        "admin/matches/list.html",
        pagination=pagination,
        filters={
            "q": search,
            "tournament": tournament_id,
            "sport": sport_id,
            "status": status,
        },
        sports=sport_choices(active_only=False),
        tournaments=tournaments,
        statuses=MATCH_STATUSES,
    )


@matches_bp.route("/<int:match_id>/edit", methods=["GET", "POST"])
@login_required
@roles_required("admin")
def edit(match_id: int):
    match = db.session.get(Match, match_id)
    if match is None:
        flash(_("Match not found."), "danger")
        return redirect(url_for("admin_matches.matches"))

    form = MatchForm(obj=match)
    _set_match_choices(form, match)
    if not form.is_submitted():
        tz = ZoneInfo(current_app.config["APP_TIMEZONE"])
        form.scheduled_at.data = match.scheduled_at.astimezone(tz).replace(tzinfo=None)
        side_a = match.side("A")
        side_b = match.side("B")
        form.side_a_entry_id.data = side_a.entry_id if side_a else None
        form.side_b_entry_id.data = side_b.entry_id if side_b else None
        form.side_a_label.data = side_a.display_name_snapshot if side_a else ""
        form.side_b_label.data = side_b.display_name_snapshot if side_b else ""
        official = next(
            (item for item in match.officials if item.role in {"referee", "umpire"}),
            None,
        )
        form.official_id.data = official.user_id if official else None

    if form.validate_on_submit():
        before = match_snapshot(match)
        try:
            update_match(
                match,
                scheduled_at=form.scheduled_at.data,
                status=form.status.data,
                side_a_entry_id=form.side_a_entry_id.data,
                side_b_entry_id=form.side_b_entry_id.data,
                side_a_label=form.side_a_label.data,
                side_b_label=form.side_b_label.data,
                venue_id=form.venue_id.data,
                scorer_id=form.scorer_id.data,
                official_id=form.official_id.data,
                round_name=form.round_name.data,
                group_name=form.group_name.data,
                stage=form.stage.data,
                winner_side=form.winner_side.data or None,
                result_summary=form.result_summary.data,
            )
        except ValueError as error:
            db.session.rollback()
            flash(str(error), "danger")
        else:
            record_audit(
                current_user,
                "match_updated",
                "match",
                match.id,
                before_data=before,
                after_data=match_snapshot(match),
            )
            db.session.commit()
            flash(_("Match updated."), "success")
            return redirect(url_for("admin_matches.matches"))
    return render_template("admin/matches/form.html", form=form, match=match)
