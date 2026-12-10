from __future__ import annotations

from datetime import date, datetime, time

from flask import (
    Blueprint,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_babel import gettext as _
from flask_login import current_user, login_required
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from wtforms import SelectChoice

from app.blueprints.admin.community_forms import select_choices
from app.blueprints.admin.tournament_forms import (
    EntryForm,
    FixtureForm,
    StaffForm,
    StatusForm,
    TournamentForm,
)
from app.extensions import db
from app.models import Match, SportCategory, Tournament, TournamentEntry, TournamentStaff
from app.services.audit import record_audit
from app.services.fixtures import (
    create_manual_match,
    generate_fixtures,
    official_choices,
    scorer_choices,
)
from app.services.locations import location_choices
from app.services.scoring.rules import ruleset_choices
from app.services.sports import sport_choices
from app.services.standings import compute_standings
from app.services.tournaments import (
    STATUS_TRANSITIONS,
    add_entry,
    add_staff,
    change_status,
    create_tournament,
    entry_choices,
    list_tournaments,
    parse_decimal,
    participant_choices,
    remove_entry,
    remove_staff,
    staff_user_choices,
    update_entry_status,
    update_tournament,
)
from app.services.venues import venue_choices
from app.utils.auth import roles_required

tournaments_bp = Blueprint("admin_tournaments", __name__, url_prefix="/admin/tournaments")


def _category_choices():
    categories = db.session.scalars(
        select(SportCategory)
        .options(selectinload(SportCategory.sport))
        .order_by(SportCategory.sport_id, SportCategory.sort_order)
    ).all()
    return [(category.id, f"{category.sport.name} — {category.name}") for category in categories]


def _venue_choices():
    return venue_choices()


def _set_tournament_choices(form: TournamentForm) -> None:
    form.sport_id.choices = select_choices(sport_choices(active_only=False), "— Select sport —")
    form.category_id.choices = select_choices(_category_choices(), "— Select category —")
    form.location_id.choices = select_choices(location_choices(), "— Select location —")
    form.venue_id.choices = select_choices(_venue_choices(), "— No venue —")
    form.ruleset_id.choices = select_choices(ruleset_choices(), "— Select ruleset —")


def _set_entry_choices(form: EntryForm, tournament: Tournament) -> None:
    entry_type = (
        "player"
        if tournament.category.participant_type == "individual"
        else tournament.category.participant_type
    )
    form.entry_type.data = entry_type
    form.participant_id.choices = select_choices(
        participant_choices(entry_type),
        "— Select participant —",
    )


def _set_fixture_choices(form: FixtureForm, tournament: Tournament) -> None:
    form.side_a_entry_id.choices = select_choices(entry_choices(tournament), "— Select entry —")
    form.side_b_entry_id.choices = select_choices(entry_choices(tournament), "— Select entry —")
    form.venue_id.choices = select_choices(_venue_choices(), "— Tournament venue —")
    form.scorer_id.choices = select_choices(scorer_choices(), "— No scorer —")
    form.official_id.choices = select_choices(
        official_choices(tournament.sport.code), "— No official —"
    )


def _tournament_snapshot(tournament: Tournament) -> dict:
    return {
        "id": tournament.id,
        "name": tournament.name,
        "sport_id": tournament.sport_id,
        "category_id": tournament.category_id,
        "format": tournament.format,
        "status": tournament.status,
        "start_date": tournament.start_date.isoformat(),
        "end_date": tournament.end_date.isoformat(),
    }


def _entry_snapshot(entry: TournamentEntry) -> dict:
    return {
        "id": entry.id,
        "display_name": entry.display_name,
        "entry_type": entry.entry_type,
        "status": entry.status,
        "seed": entry.seed,
    }


@tournaments_bp.get("/")
@login_required
@roles_required("admin")
def tournaments():
    search = request.args.get("q", "").strip()
    sport_id = request.args.get("sport", type=int)
    status = request.args.get("status", "").strip()
    pagination = list_tournaments(
        search=search,
        sport_id=sport_id,
        status=status,
        page=request.args.get("page", 1, type=int),
    )
    return render_template(
        "admin/tournaments/list.html",
        pagination=pagination,
        filters={"q": search, "sport": sport_id, "status": status},
        sports=sport_choices(active_only=False),
    )


@tournaments_bp.route("/new", methods=["GET", "POST"])
@login_required
@roles_required("admin")
def new():
    form = TournamentForm()
    _set_tournament_choices(form)
    if not form.is_submitted():
        form.start_date.data = date.today()
        form.end_date.data = date.today()
        form.status.data = "draft"
        form.format.data = "round_robin"
    if form.validate_on_submit():
        try:
            tournament = create_tournament(
                name=form.name.data,
                sport_id=form.sport_id.data,
                category_id=form.category_id.data,
                organizer_id=current_user.id,
                location_id=form.location_id.data,
                venue_id=form.venue_id.data,
                ruleset_id=form.ruleset_id.data,
                start_date=form.start_date.data,
                end_date=form.end_date.data,
                registration_deadline=form.registration_deadline.data,
                registration_fee=parse_decimal(form.registration_fee.data),
                prize_info=form.prize_info.data,
                description=form.description.data,
                format=form.format.data,
                status=form.status.data,
                max_entries=form.max_entries.data,
                image=form.image.data,
            )
        except ValueError as error:
            db.session.rollback()
            flash(str(error), "danger")
        else:
            record_audit(
                current_user,
                "tournament_created",
                "tournament",
                tournament.id,
                after_data=_tournament_snapshot(tournament),
            )
            db.session.commit()
            flash(_("Tournament created."), "success")
            return redirect(url_for("admin_tournaments.detail", tournament_id=tournament.id))
    return render_template("admin/tournaments/form.html", form=form, tournament=None)


@tournaments_bp.route("/<int:tournament_id>/edit", methods=["GET", "POST"])
@login_required
@roles_required("admin")
def edit(tournament_id: int):
    tournament = db.session.get(Tournament, tournament_id)
    if tournament is None:
        flash(_("Tournament not found."), "danger")
        return redirect(url_for("admin_tournaments.tournaments"))

    form = TournamentForm(obj=tournament)
    _set_tournament_choices(form)
    if form.validate_on_submit():
        before = _tournament_snapshot(tournament)
        try:
            update_tournament(
                tournament,
                name=form.name.data,
                sport_id=form.sport_id.data,
                category_id=form.category_id.data,
                location_id=form.location_id.data,
                venue_id=form.venue_id.data,
                ruleset_id=form.ruleset_id.data,
                start_date=form.start_date.data,
                end_date=form.end_date.data,
                registration_deadline=form.registration_deadline.data,
                registration_fee=parse_decimal(form.registration_fee.data),
                prize_info=form.prize_info.data,
                description=form.description.data,
                format=form.format.data,
                status=form.status.data,
                max_entries=form.max_entries.data,
                image=form.image.data,
            )
        except ValueError as error:
            db.session.rollback()
            flash(str(error), "danger")
        else:
            record_audit(
                current_user,
                "tournament_updated",
                "tournament",
                tournament.id,
                before_data=before,
                after_data=_tournament_snapshot(tournament),
            )
            db.session.commit()
            flash(_("Tournament updated."), "success")
            return redirect(url_for("admin_tournaments.detail", tournament_id=tournament.id))
    return render_template("admin/tournaments/form.html", form=form, tournament=tournament)


@tournaments_bp.get("/<int:tournament_id>")
@login_required
@roles_required("admin")
def detail(tournament_id: int):
    tournament = db.session.get(Tournament, tournament_id)
    if tournament is None:
        flash(_("Tournament not found."), "danger")
        return redirect(url_for("admin_tournaments.tournaments"))

    entries = db.session.scalars(
        select(TournamentEntry)
        .where(TournamentEntry.tournament_id == tournament.id)
        .options(
            selectinload(TournamentEntry.team),
            selectinload(TournamentEntry.player),
            selectinload(TournamentEntry.pair),
        )
        .order_by(
            TournamentEntry.seed.is_(None),
            TournamentEntry.seed,
            TournamentEntry.display_name,
        )
    ).all()
    matches = db.session.scalars(
        select(Match)
        .where(Match.tournament_id == tournament.id)
        .options(selectinload(Match.sides), selectinload(Match.scorer))
        .order_by(Match.scheduled_at)
    ).all()
    standings = compute_standings(tournament) if tournament.format != "knockout" else []
    allowed_statuses = sorted(STATUS_TRANSITIONS.get(tournament.status, set()))
    status_form = StatusForm()
    status_form.status.choices = [
        SelectChoice(value, value.replace("_", " ").title()) for value in allowed_statuses
    ]
    staff_form = StaffForm()
    staff_form.user_id.choices = select_choices(staff_user_choices(), "— Select user —")
    return render_template(
        "admin/tournaments/detail.html",
        tournament=tournament,
        entries=entries,
        matches=matches,
        standings=standings,
        status_form=status_form,
        allowed_statuses=allowed_statuses,
        staff_form=staff_form,
    )


@tournaments_bp.post("/<int:tournament_id>/status")
@login_required
@roles_required("admin")
def status(tournament_id: int):
    tournament = db.session.get(Tournament, tournament_id)
    if tournament is None:
        flash(_("Tournament not found."), "danger")
        return redirect(url_for("admin_tournaments.tournaments"))
    form = StatusForm()
    form.status.choices = [
        SelectChoice(value, value.replace("_", " ").title())
        for value in sorted(STATUS_TRANSITIONS.get(tournament.status, set()))
    ]
    if form.validate_on_submit():
        before = _tournament_snapshot(tournament)
        try:
            change_status(tournament, form.status.data)
        except ValueError as error:
            flash(str(error), "danger")
        else:
            record_audit(
                current_user,
                "tournament_status_changed",
                "tournament",
                tournament.id,
                before_data=before,
                after_data=_tournament_snapshot(tournament),
            )
            db.session.commit()
            flash(_("Tournament status updated."), "success")
    return redirect(url_for("admin_tournaments.detail", tournament_id=tournament.id))


@tournaments_bp.post("/<int:tournament_id>/generate-fixtures")
@login_required
@roles_required("admin")
def generate(tournament_id: int):
    tournament = db.session.get(Tournament, tournament_id)
    if tournament is None:
        flash(_("Tournament not found."), "danger")
        return redirect(url_for("admin_tournaments.tournaments"))
    try:
        matches = generate_fixtures(tournament, current_user.id)
    except ValueError as error:
        db.session.rollback()
        flash(str(error), "danger")
    else:
        record_audit(
            current_user,
            "fixtures_generated",
            "tournament",
            tournament.id,
            after_data={"match_count": len(matches)},
        )
        db.session.commit()
        flash(_("Fixtures generated."), "success")
    return redirect(url_for("admin_tournaments.detail", tournament_id=tournament.id))


@tournaments_bp.route("/<int:tournament_id>/entries/new", methods=["GET", "POST"])
@login_required
@roles_required("admin")
def entry_new(tournament_id: int):
    tournament = db.session.get(Tournament, tournament_id)
    if tournament is None:
        flash(_("Tournament not found."), "danger")
        return redirect(url_for("admin_tournaments.tournaments"))
    form = EntryForm()
    if not form.is_submitted():
        form.status.data = "approved"
    _set_entry_choices(form, tournament)
    if form.validate_on_submit():
        try:
            entry = add_entry(
                tournament,
                entry_type=form.entry_type.data,
                participant_id=form.participant_id.data,
                seed=form.seed.data,
                status=form.status.data,
                registered_by_id=current_user.id,
                notes=form.notes.data,
            )
        except ValueError as error:
            db.session.rollback()
            flash(str(error), "danger")
        else:
            record_audit(
                current_user,
                "entry_created",
                "tournament_entry",
                entry.id,
                after_data=_entry_snapshot(entry),
            )
            db.session.commit()
            flash(_("Entry added."), "success")
            return redirect(url_for("admin_tournaments.detail", tournament_id=tournament.id))
    return render_template("admin/tournaments/entry_form.html", form=form, tournament=tournament)


@tournaments_bp.post("/<int:tournament_id>/entries/<int:entry_id>/status")
@login_required
@roles_required("admin")
def entry_status(tournament_id: int, entry_id: int):
    tournament = db.session.get(Tournament, tournament_id)
    entry = db.session.get(TournamentEntry, entry_id)
    if tournament is None or entry is None or entry.tournament_id != tournament.id:
        flash(_("Entry not found."), "danger")
        return redirect(url_for("admin_tournaments.tournaments"))
    status = request.form.get("status", "")
    before = _entry_snapshot(entry)
    try:
        update_entry_status(entry, status)
    except ValueError as error:
        flash(str(error), "danger")
    else:
        record_audit(
            current_user,
            "entry_status_changed",
            "tournament_entry",
            entry.id,
            before_data=before,
            after_data=_entry_snapshot(entry),
        )
        db.session.commit()
        flash(_("Entry status updated."), "success")
    return redirect(url_for("admin_tournaments.detail", tournament_id=tournament.id))


@tournaments_bp.post("/<int:tournament_id>/entries/<int:entry_id>/remove")
@login_required
@roles_required("admin")
def entry_remove(tournament_id: int, entry_id: int):
    tournament = db.session.get(Tournament, tournament_id)
    entry = db.session.get(TournamentEntry, entry_id)
    if tournament is None or entry is None or entry.tournament_id != tournament.id:
        flash(_("Entry not found."), "danger")
        return redirect(url_for("admin_tournaments.tournaments"))
    before = _entry_snapshot(entry)
    try:
        remove_entry(entry)
    except ValueError as error:
        flash(str(error), "danger")
    else:
        record_audit(
            current_user,
            "entry_withdrawn",
            "tournament_entry",
            entry.id,
            before_data=before,
            after_data=_entry_snapshot(entry),
        )
        db.session.commit()
        flash(_("Entry withdrawn."), "success")
    return redirect(url_for("admin_tournaments.detail", tournament_id=tournament.id))


@tournaments_bp.route("/<int:tournament_id>/fixtures/new", methods=["GET", "POST"])
@login_required
@roles_required("admin")
def fixture_new(tournament_id: int):
    tournament = db.session.get(Tournament, tournament_id)
    if tournament is None:
        flash(_("Tournament not found."), "danger")
        return redirect(url_for("admin_tournaments.tournaments"))
    form = FixtureForm()
    _set_fixture_choices(form, tournament)
    if not form.is_submitted():
        form.scheduled_at.data = datetime.combine(tournament.start_date, time(9, 0))
        form.status.data = "scheduled"
    if form.validate_on_submit():
        try:
            match = create_manual_match(
                tournament,
                side_a_entry_id=form.side_a_entry_id.data,
                side_b_entry_id=form.side_b_entry_id.data,
                scheduled_at=form.scheduled_at.data,
                created_by_id=current_user.id,
                venue_id=form.venue_id.data,
                scorer_id=form.scorer_id.data,
                official_id=form.official_id.data,
                round_name=form.round_name.data,
                group_name=form.group_name.data,
                stage=form.stage.data,
                status=form.status.data,
            )
        except ValueError as error:
            db.session.rollback()
            flash(str(error), "danger")
        else:
            record_audit(
                current_user,
                "fixture_created",
                "match",
                match.id,
                after_data={"slug": match.slug, "status": match.status},
            )
            db.session.commit()
            flash(_("Fixture created."), "success")
            return redirect(url_for("admin_tournaments.detail", tournament_id=tournament.id))
    return render_template("admin/tournaments/fixture_form.html", form=form, tournament=tournament)


@tournaments_bp.post("/<int:tournament_id>/staff/add")
@login_required
@roles_required("admin")
def staff_add(tournament_id: int):
    tournament = db.session.get(Tournament, tournament_id)
    if tournament is None:
        flash(_("Tournament not found."), "danger")
        return redirect(url_for("admin_tournaments.tournaments"))
    form = StaffForm()
    form.user_id.choices = select_choices(staff_user_choices(), "— Select user —")
    if form.validate_on_submit():
        try:
            staff = add_staff(tournament, form.user_id.data, form.role.data)
        except ValueError as error:
            flash(str(error), "danger")
        else:
            record_audit(
                current_user,
                "staff_assigned",
                "tournament_staff",
                staff.id,
                after_data={"user_id": staff.user_id, "role": staff.role},
            )
            db.session.commit()
            flash(_("Staff member assigned."), "success")
    return redirect(url_for("admin_tournaments.detail", tournament_id=tournament.id))


@tournaments_bp.post("/<int:tournament_id>/staff/<int:staff_id>/remove")
@login_required
@roles_required("admin")
def staff_remove(tournament_id: int, staff_id: int):
    tournament = db.session.get(Tournament, tournament_id)
    staff = db.session.get(TournamentStaff, staff_id)
    if tournament is None or staff is None or staff.tournament_id != tournament.id:
        flash(_("Staff member not found."), "danger")
        return redirect(url_for("admin_tournaments.tournaments"))
    try:
        remove_staff(staff)
    except ValueError as error:
        flash(str(error), "danger")
    else:
        record_audit(
            current_user,
            "staff_removed",
            "tournament_staff",
            staff_id,
            before_data={"user_id": staff.user_id, "role": staff.role},
        )
        db.session.commit()
        flash(_("Staff member removed."), "success")
    return redirect(url_for("admin_tournaments.detail", tournament_id=tournament.id))
