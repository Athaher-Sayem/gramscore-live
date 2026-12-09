from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_babel import gettext as _
from flask_login import current_user, login_required

from app.blueprints.admin.community_forms import VenueForm, select_choices
from app.extensions import db
from app.services.audit import record_audit
from app.services.locations import location_choices
from app.services.sports import sport_choices
from app.services.venues import (
    build_facilities,
    create_venue,
    get_venue,
    list_venues,
    toggle_venue,
    update_venue,
)
from app.utils.auth import roles_required

venues_bp = Blueprint("admin_venues", __name__, url_prefix="/admin/venues")


def _snapshot(venue) -> dict:
    return {
        "id": venue.id,
        "name": venue.name,
        "venue_type": venue.venue_type,
        "location_id": venue.location_id,
        "sports": [sport.code for sport in venue.sports],
        "is_active": venue.is_active,
    }


def _set_choices(form: VenueForm) -> None:
    form.location_id.choices = select_choices(location_choices(), "— Select location —")
    form.sport_ids.choices = select_choices(sport_choices())


@venues_bp.get("/")
@login_required
@roles_required("admin")
def venues():
    search = request.args.get("q", "").strip()
    sport_id = request.args.get("sport", type=int)
    location_id = request.args.get("location", type=int)
    pagination = list_venues(
        search=search,
        sport_id=sport_id,
        location_id=location_id,
        page=request.args.get("page", 1, type=int),
    )
    return render_template(
        "admin/venues/list.html",
        pagination=pagination,
        filters={"q": search, "sport": sport_id, "location": location_id},
        sports=sport_choices(),
        locations=location_choices(),
    )


@venues_bp.route("/new", methods=["GET", "POST"])
@login_required
@roles_required("admin")
def new():
    form = VenueForm()
    _set_choices(form)
    if form.validate_on_submit():
        try:
            facilities = build_facilities(
                form.football_fields.data or 0,
                form.cricket_grounds.data or 0,
                form.badminton_courts.data or 0,
            )
            venue = create_venue(
                name=form.name.data,
                venue_type=form.venue_type.data,
                location_id=form.location_id.data,
                sport_ids=form.sport_ids.data,
                address=form.address.data,
                description=form.description.data,
                facilities=facilities,
                photo=form.photo.data,
                is_active=form.is_active.data,
            )
        except ValueError as error:
            flash(str(error), "danger")
        else:
            record_audit(
                current_user,
                "venue_created",
                "venue",
                venue.id,
                after_data=_snapshot(venue),
            )
            db.session.commit()
            flash(_("Venue created."), "success")
            return redirect(url_for("admin_venues.venues"))
    return render_template("admin/venues/form.html", form=form, venue=None)


@venues_bp.route("/<int:venue_id>/edit", methods=["GET", "POST"])
@login_required
@roles_required("admin")
def edit(venue_id: int):
    venue = get_venue(venue_id)
    if venue is None:
        flash(_("Venue not found."), "danger")
        return redirect(url_for("admin_venues.venues"))

    form = VenueForm(obj=venue)
    _set_choices(form)
    if not form.is_submitted():
        form.sport_ids.data = [sport.id for sport in venue.sports]
        form.football_fields.data = venue.facilities.get("football_fields", 0)
        form.cricket_grounds.data = venue.facilities.get("cricket_grounds", 0)
        form.badminton_courts.data = venue.facilities.get("badminton_courts", 0)

    if form.validate_on_submit():
        before = _snapshot(venue)
        try:
            facilities = build_facilities(
                form.football_fields.data or 0,
                form.cricket_grounds.data or 0,
                form.badminton_courts.data or 0,
            )
            update_venue(
                venue,
                name=form.name.data,
                venue_type=form.venue_type.data,
                location_id=form.location_id.data,
                sport_ids=form.sport_ids.data,
                address=form.address.data,
                description=form.description.data,
                facilities=facilities,
                photo=form.photo.data,
                is_active=form.is_active.data,
            )
        except ValueError as error:
            flash(str(error), "danger")
        else:
            record_audit(
                current_user,
                "venue_updated",
                "venue",
                venue.id,
                before_data=before,
                after_data=_snapshot(venue),
            )
            db.session.commit()
            flash(_("Venue updated."), "success")
            return redirect(url_for("admin_venues.venues"))
    return render_template("admin/venues/form.html", form=form, venue=venue)


@venues_bp.post("/<int:venue_id>/toggle-active")
@login_required
@roles_required("admin")
def toggle_active(venue_id: int):
    venue = get_venue(venue_id)
    if venue is None:
        flash(_("Venue not found."), "danger")
        return redirect(url_for("admin_venues.venues"))
    before = _snapshot(venue)
    toggle_venue(venue)
    action = "venue_activated" if venue.is_active else "venue_archived"
    record_audit(
        current_user,
        action,
        "venue",
        venue.id,
        before_data=before,
        after_data=_snapshot(venue),
    )
    db.session.commit()
    flash(_("Venue status updated."), "success")
    return redirect(url_for("admin_venues.venues"))
