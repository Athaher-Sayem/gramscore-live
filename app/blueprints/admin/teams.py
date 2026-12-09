from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_babel import gettext as _
from flask_login import current_user, login_required

from app.blueprints.admin.community_forms import MembershipForm, TeamForm, select_choices
from app.extensions import db
from app.models import TeamMembership
from app.services.audit import record_audit
from app.services.locations import location_choices
from app.services.players import player_choices
from app.services.sports import sport_choices
from app.services.teams import (
    add_member,
    create_team,
    get_team,
    list_teams,
    manager_choices,
    remove_member,
    team_roster,
    toggle_team,
    update_member,
    update_team,
)
from app.utils.auth import roles_required

teams_bp = Blueprint("admin_teams", __name__, url_prefix="/admin/teams")


def _team_snapshot(team) -> dict:
    return {
        "id": team.id,
        "name": team.name,
        "short_name": team.short_name,
        "sport_id": team.sport_id,
        "home_location_id": team.home_location_id,
        "is_active": team.is_active,
    }


def _membership_snapshot(membership) -> dict:
    return {
        "id": membership.id,
        "team_id": membership.team_id,
        "player_id": membership.player_id,
        "jersey_number": membership.jersey_number,
        "is_captain": membership.is_captain,
        "is_vice_captain": membership.is_vice_captain,
        "is_active": membership.is_active,
    }


def _set_team_choices(form: TeamForm) -> None:
    form.sport_id.choices = select_choices(sport_choices(), "— Select sport —")
    form.home_location_id.choices = select_choices(location_choices(), "— No home location —")
    form.manager_id.choices = select_choices(manager_choices(), "— No manager —")


@teams_bp.get("/")
@login_required
@roles_required("admin")
def teams():
    search = request.args.get("q", "").strip()
    sport_id = request.args.get("sport", type=int)
    active = request.args.get("active", "").strip()
    pagination = list_teams(
        search=search,
        sport_id=sport_id,
        active=active,
        page=request.args.get("page", 1, type=int),
    )
    return render_template(
        "admin/teams/list.html",
        pagination=pagination,
        filters={"q": search, "sport": sport_id, "active": active},
        sports=sport_choices(active_only=False),
    )


@teams_bp.route("/new", methods=["GET", "POST"])
@login_required
@roles_required("admin")
def new():
    form = TeamForm()
    _set_team_choices(form)
    if form.validate_on_submit():
        try:
            team = create_team(
                name=form.name.data,
                sport_id=form.sport_id.data,
                short_name=form.short_name.data,
                home_location_id=form.home_location_id.data,
                founded_year=form.founded_year.data,
                manager_id=form.manager_id.data,
                coach_name=form.coach_name.data,
                color_primary=form.color_primary.data,
                color_secondary=form.color_secondary.data,
                contact_phone=form.contact_phone.data,
                contact_email=form.contact_email.data,
                description=form.description.data,
                logo=form.logo.data,
                is_active=form.is_active.data,
            )
        except ValueError as error:
            flash(str(error), "danger")
        else:
            record_audit(
                current_user,
                "team_created",
                "team",
                team.id,
                after_data=_team_snapshot(team),
            )
            db.session.commit()
            flash(_("Team created."), "success")
            return redirect(url_for("admin_teams.teams"))
    return render_template("admin/teams/form.html", form=form, team=None)


@teams_bp.route("/<int:team_id>/edit", methods=["GET", "POST"])
@login_required
@roles_required("admin")
def edit(team_id: int):
    team = get_team(team_id)
    if team is None:
        flash(_("Team not found."), "danger")
        return redirect(url_for("admin_teams.teams"))

    form = TeamForm(obj=team)
    _set_team_choices(form)
    if form.validate_on_submit():
        before = _team_snapshot(team)
        try:
            update_team(
                team,
                name=form.name.data,
                sport_id=form.sport_id.data,
                short_name=form.short_name.data,
                home_location_id=form.home_location_id.data,
                founded_year=form.founded_year.data,
                manager_id=form.manager_id.data,
                coach_name=form.coach_name.data,
                color_primary=form.color_primary.data,
                color_secondary=form.color_secondary.data,
                contact_phone=form.contact_phone.data,
                contact_email=form.contact_email.data,
                description=form.description.data,
                logo=form.logo.data,
                is_active=form.is_active.data,
            )
        except ValueError as error:
            flash(str(error), "danger")
        else:
            record_audit(
                current_user,
                "team_updated",
                "team",
                team.id,
                before_data=before,
                after_data=_team_snapshot(team),
            )
            db.session.commit()
            flash(_("Team updated."), "success")
            return redirect(url_for("admin_teams.teams"))
    return render_template("admin/teams/form.html", form=form, team=team)


@teams_bp.post("/<int:team_id>/toggle-active")
@login_required
@roles_required("admin")
def toggle_active(team_id: int):
    team = get_team(team_id)
    if team is None:
        flash(_("Team not found."), "danger")
        return redirect(url_for("admin_teams.teams"))
    before = _team_snapshot(team)
    toggle_team(team)
    action = "team_activated" if team.is_active else "team_archived"
    record_audit(
        current_user,
        action,
        "team",
        team.id,
        before_data=before,
        after_data=_team_snapshot(team),
    )
    db.session.commit()
    flash(_("Team status updated."), "success")
    return redirect(url_for("admin_teams.teams"))


@teams_bp.get("/<int:team_id>/roster")
@login_required
@roles_required("admin")
def roster(team_id: int):
    team = get_team(team_id)
    if team is None:
        flash(_("Team not found."), "danger")
        return redirect(url_for("admin_teams.teams"))
    form = MembershipForm()
    form.player_id.choices = select_choices(player_choices(), "— Select player —")
    return render_template(
        "admin/teams/roster.html",
        team=team,
        memberships=team_roster(team),
        form=form,
    )


@teams_bp.post("/<int:team_id>/roster/add")
@login_required
@roles_required("admin")
def roster_add(team_id: int):
    team = get_team(team_id)
    if team is None:
        flash(_("Team not found."), "danger")
        return redirect(url_for("admin_teams.teams"))
    form = MembershipForm()
    form.player_id.choices = select_choices(player_choices(), "— Select player —")
    if form.validate_on_submit():
        try:
            membership = add_member(
                team,
                player_id=form.player_id.data,
                jersey_number=form.jersey_number.data,
                position=form.position.data,
                is_captain=form.is_captain.data,
                is_vice_captain=form.is_vice_captain.data,
            )
        except ValueError as error:
            flash(str(error), "danger")
        else:
            record_audit(
                current_user,
                "roster_member_added",
                "team_membership",
                membership.id,
                after_data=_membership_snapshot(membership),
            )
            db.session.commit()
            flash(_("Player added to the roster."), "success")
            return redirect(url_for("admin_teams.roster", team_id=team.id))
    return render_template(
        "admin/teams/roster.html",
        team=team,
        memberships=team_roster(team),
        form=form,
    )


@teams_bp.route("/<int:team_id>/roster/<int:membership_id>/edit", methods=["GET", "POST"])
@login_required
@roles_required("admin")
def roster_edit(team_id: int, membership_id: int):
    team = get_team(team_id)
    membership = db.get_or_404(TeamMembership, membership_id)
    if team is None or membership.team_id != team.id:
        flash(_("Roster member not found."), "danger")
        return redirect(url_for("admin_teams.teams"))

    form = MembershipForm(obj=membership)
    form.player_id.choices = select_choices(
        [(membership.player_id, membership.player.display_name)]
    )
    if not form.is_submitted():
        form.player_id.data = membership.player_id
    if form.validate_on_submit():
        before = _membership_snapshot(membership)
        try:
            update_member(
                membership,
                jersey_number=form.jersey_number.data,
                position=form.position.data,
                is_captain=form.is_captain.data,
                is_vice_captain=form.is_vice_captain.data,
                is_active=form.is_active.data,
            )
        except ValueError as error:
            flash(str(error), "danger")
        else:
            record_audit(
                current_user,
                "roster_member_updated",
                "team_membership",
                membership.id,
                before_data=before,
                after_data=_membership_snapshot(membership),
            )
            db.session.commit()
            flash(_("Roster member updated."), "success")
            return redirect(url_for("admin_teams.roster", team_id=team.id))
    return render_template(
        "admin/teams/roster_form.html",
        team=team,
        membership=membership,
        form=form,
    )


@teams_bp.post("/<int:team_id>/roster/<int:membership_id>/remove")
@login_required
@roles_required("admin")
def roster_remove(team_id: int, membership_id: int):
    team = get_team(team_id)
    membership = db.get_or_404(TeamMembership, membership_id)
    if team is None or membership.team_id != team.id:
        flash(_("Roster member not found."), "danger")
        return redirect(url_for("admin_teams.teams"))
    before = _membership_snapshot(membership)
    remove_member(membership)
    record_audit(
        current_user,
        "roster_member_removed",
        "team_membership",
        membership.id,
        before_data=before,
        after_data=_membership_snapshot(membership),
    )
    db.session.commit()
    flash(_("Player removed from the roster."), "success")
    return redirect(url_for("admin_teams.roster", team_id=team.id))
