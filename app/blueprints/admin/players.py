from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_babel import gettext as _
from flask_login import current_user, login_required

from app.blueprints.admin.community_forms import PlayerForm, select_choices
from app.extensions import db
from app.services.audit import record_audit
from app.services.locations import location_choices
from app.services.players import (
    create_player,
    get_player,
    list_players,
    toggle_player,
    update_player,
)
from app.services.sports import sport_choices
from app.utils.auth import roles_required

players_bp = Blueprint("admin_players", __name__, url_prefix="/admin/players")


def _snapshot(player) -> dict:
    return {
        "id": player.id,
        "full_name": player.full_name,
        "display_name": player.display_name,
        "primary_sport_id": player.primary_sport_id,
        "is_public": player.is_public,
        "is_active": player.is_active,
    }


def _set_choices(form: PlayerForm) -> None:
    form.primary_location_id.choices = select_choices(
        location_choices(active_only=False), "— No location —"
    )
    form.primary_sport_id.choices = select_choices(
        sport_choices(active_only=False), "— No primary sport —"
    )


@players_bp.get("/")
@login_required
@roles_required("admin")
def players():
    search = request.args.get("q", "").strip()
    sport_id = request.args.get("sport", type=int)
    active = request.args.get("active", "").strip()
    pagination = list_players(
        search=search,
        sport_id=sport_id,
        active=active,
        page=request.args.get("page", 1, type=int),
    )
    return render_template(
        "admin/players/list.html",
        pagination=pagination,
        filters={"q": search, "sport": sport_id, "active": active},
        sports=sport_choices(active_only=False),
    )


@players_bp.route("/new", methods=["GET", "POST"])
@login_required
@roles_required("admin")
def new():
    form = PlayerForm()
    _set_choices(form)
    if form.validate_on_submit():
        try:
            player = create_player(
                full_name=form.full_name.data,
                display_name=form.display_name.data,
                nickname=form.nickname.data,
                primary_location_id=form.primary_location_id.data,
                primary_sport_id=form.primary_sport_id.data,
                position=form.position.data,
                gender=form.gender.data or None,
                age_category=form.age_category.data or None,
                biography=form.biography.data,
                contact_phone=form.contact_phone.data,
                contact_email=form.contact_email.data,
                is_public=form.is_public.data,
                is_active=form.is_active.data,
                photo=form.photo.data,
            )
        except ValueError as error:
            flash(str(error), "danger")
        else:
            record_audit(
                current_user,
                "player_created",
                "player",
                player.id,
                after_data=_snapshot(player),
            )
            db.session.commit()
            flash(_("Player created."), "success")
            return redirect(url_for("admin_players.players"))
    return render_template("admin/players/form.html", form=form, player=None)


@players_bp.route("/<int:player_id>/edit", methods=["GET", "POST"])
@login_required
@roles_required("admin")
def edit(player_id: int):
    player = get_player(player_id)
    if player is None:
        flash(_("Player not found."), "danger")
        return redirect(url_for("admin_players.players"))

    form = PlayerForm(obj=player)
    _set_choices(form)
    if form.validate_on_submit():
        before = _snapshot(player)
        try:
            update_player(
                player,
                full_name=form.full_name.data,
                display_name=form.display_name.data,
                nickname=form.nickname.data,
                primary_location_id=form.primary_location_id.data,
                primary_sport_id=form.primary_sport_id.data,
                position=form.position.data,
                gender=form.gender.data or None,
                age_category=form.age_category.data or None,
                biography=form.biography.data,
                contact_phone=form.contact_phone.data,
                contact_email=form.contact_email.data,
                is_public=form.is_public.data,
                is_active=form.is_active.data,
                photo=form.photo.data,
            )
        except ValueError as error:
            flash(str(error), "danger")
        else:
            record_audit(
                current_user,
                "player_updated",
                "player",
                player.id,
                before_data=before,
                after_data=_snapshot(player),
            )
            db.session.commit()
            flash(_("Player updated."), "success")
            return redirect(url_for("admin_players.players"))
    return render_template("admin/players/form.html", form=form, player=player)


@players_bp.post("/<int:player_id>/toggle-active")
@login_required
@roles_required("admin")
def toggle_active(player_id: int):
    player = get_player(player_id)
    if player is None:
        flash(_("Player not found."), "danger")
        return redirect(url_for("admin_players.players"))
    before = _snapshot(player)
    toggle_player(player)
    action = "player_activated" if player.is_active else "player_archived"
    record_audit(
        current_user,
        action,
        "player",
        player.id,
        before_data=before,
        after_data=_snapshot(player),
    )
    db.session.commit()
    flash(_("Player status updated."), "success")
    return redirect(url_for("admin_players.players"))
