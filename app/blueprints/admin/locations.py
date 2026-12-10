from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_babel import gettext as _
from flask_login import current_user, login_required

from app.blueprints.admin.community_forms import LocationForm, select_choices
from app.extensions import db
from app.models.location import LOCATION_TYPES
from app.services.audit import record_audit
from app.services.locations import (
    create_location,
    get_location,
    list_locations,
    location_choices,
    toggle_location,
    update_location,
)
from app.utils.auth import roles_required

locations_bp = Blueprint("admin_locations", __name__, url_prefix="/admin/locations")


def _snapshot(location) -> dict:
    return {
        "id": location.id,
        "name": location.name,
        "location_type": location.location_type,
        "parent_id": location.parent_id,
        "is_active": location.is_active,
    }


@locations_bp.get("/")
@login_required
@roles_required("admin")
def locations():
    search = request.args.get("q", "").strip()
    location_type = request.args.get("type", "").strip()
    pagination = list_locations(
        search=search,
        location_type=location_type,
        page=request.args.get("page", 1, type=int),
    )
    return render_template(
        "admin/locations/list.html",
        pagination=pagination,
        filters={"q": search, "type": location_type},
        location_types=LOCATION_TYPES,
    )


@locations_bp.route("/new", methods=["GET", "POST"])
@login_required
@roles_required("admin")
def new():
    form = LocationForm()
    form.parent_id.choices = select_choices(location_choices(), "— No parent —")
    if form.validate_on_submit():
        try:
            location = create_location(
                name=form.name.data,
                name_bn=form.name_bn.data,
                location_type=form.location_type.data,
                parent_id=form.parent_id.data,
                code=form.code.data,
                is_active=form.is_active.data,
            )
        except ValueError as error:
            flash(str(error), "danger")
        else:
            record_audit(
                current_user,
                "location_created",
                "location",
                location.id,
                after_data=_snapshot(location),
            )
            db.session.commit()
            flash(_("Location created."), "success")
            return redirect(url_for("admin_locations.locations"))
    return render_template("admin/locations/form.html", form=form, location=None)


@locations_bp.route("/<int:location_id>/edit", methods=["GET", "POST"])
@login_required
@roles_required("admin")
def edit(location_id: int):
    location = get_location(location_id)
    if location is None:
        flash(_("Location not found."), "danger")
        return redirect(url_for("admin_locations.locations"))

    form = LocationForm(obj=location)
    form.parent_id.choices = select_choices(location_choices(), "— No parent —")
    if form.validate_on_submit():
        before = _snapshot(location)
        try:
            update_location(
                location,
                name=form.name.data,
                name_bn=form.name_bn.data,
                location_type=form.location_type.data,
                parent_id=form.parent_id.data,
                code=form.code.data,
                is_active=form.is_active.data,
            )
        except ValueError as error:
            flash(str(error), "danger")
        else:
            record_audit(
                current_user,
                "location_updated",
                "location",
                location.id,
                before_data=before,
                after_data=_snapshot(location),
            )
            db.session.commit()
            flash(_("Location updated."), "success")
            return redirect(url_for("admin_locations.locations"))
    return render_template("admin/locations/form.html", form=form, location=location)


@locations_bp.post("/<int:location_id>/toggle-active")
@login_required
@roles_required("admin")
def toggle_active(location_id: int):
    location = get_location(location_id)
    if location is None:
        flash(_("Location not found."), "danger")
        return redirect(url_for("admin_locations.locations"))
    before = _snapshot(location)
    try:
        toggle_location(location)
    except ValueError as error:
        flash(str(error), "danger")
        return redirect(url_for("admin_locations.locations"))
    action = "location_activated" if location.is_active else "location_archived"
    record_audit(
        current_user,
        action,
        "location",
        location.id,
        before_data=before,
        after_data=_snapshot(location),
    )
    db.session.commit()
    flash(_("Location status updated."), "success")
    return redirect(url_for("admin_locations.locations"))
