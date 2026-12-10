from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_babel import gettext as _
from flask_login import current_user, login_required

from app.blueprints.admin.community_forms import PairForm, select_choices
from app.extensions import db
from app.services.audit import record_audit
from app.services.pairs import (
    create_pair,
    get_pair,
    list_pairs,
    toggle_pair,
    update_pair,
)
from app.services.players import player_choices
from app.utils.auth import roles_required

pairs_bp = Blueprint("admin_pairs", __name__, url_prefix="/admin/pairs")


def _snapshot(pair) -> dict:
    return {
        "id": pair.id,
        "name": pair.name,
        "player_a_id": pair.player_a_id,
        "player_b_id": pair.player_b_id,
        "status": pair.status,
        "is_active": pair.is_active,
    }


def _set_choices(form: PairForm) -> None:
    form.player_a_id.choices = select_choices(player_choices(), "— Select player —")
    form.player_b_id.choices = select_choices(player_choices(), "— Select player —")


@pairs_bp.get("/")
@login_required
@roles_required("admin")
def pairs():
    search = request.args.get("q", "").strip()
    status = request.args.get("status", "").strip()
    pagination = list_pairs(
        search=search,
        status=status,
        page=request.args.get("page", 1, type=int),
    )
    return render_template(
        "admin/pairs/list.html",
        pagination=pagination,
        filters={"q": search, "status": status},
    )


@pairs_bp.route("/new", methods=["GET", "POST"])
@login_required
@roles_required("admin")
def new():
    form = PairForm()
    _set_choices(form)
    if form.validate_on_submit():
        try:
            pair = create_pair(
                name=form.name.data,
                player_a_id=form.player_a_id.data,
                player_b_id=form.player_b_id.data,
                status=form.status.data,
                is_active=form.is_active.data,
            )
        except ValueError as error:
            flash(str(error), "danger")
        else:
            record_audit(
                current_user,
                "pair_created",
                "pair",
                pair.id,
                after_data=_snapshot(pair),
            )
            db.session.commit()
            flash(_("Pair created."), "success")
            return redirect(url_for("admin_pairs.pairs"))
    return render_template("admin/pairs/form.html", form=form, pair=None)


@pairs_bp.route("/<int:pair_id>/edit", methods=["GET", "POST"])
@login_required
@roles_required("admin")
def edit(pair_id: int):
    pair = get_pair(pair_id)
    if pair is None:
        flash(_("Pair not found."), "danger")
        return redirect(url_for("admin_pairs.pairs"))

    form = PairForm(obj=pair)
    _set_choices(form)
    if form.validate_on_submit():
        before = _snapshot(pair)
        try:
            update_pair(
                pair,
                name=form.name.data,
                player_a_id=form.player_a_id.data,
                player_b_id=form.player_b_id.data,
                status=form.status.data,
                is_active=form.is_active.data,
            )
        except ValueError as error:
            flash(str(error), "danger")
        else:
            record_audit(
                current_user,
                "pair_updated",
                "pair",
                pair.id,
                before_data=before,
                after_data=_snapshot(pair),
            )
            db.session.commit()
            flash(_("Pair updated."), "success")
            return redirect(url_for("admin_pairs.pairs"))
    return render_template("admin/pairs/form.html", form=form, pair=pair)


@pairs_bp.post("/<int:pair_id>/toggle-active")
@login_required
@roles_required("admin")
def toggle_active(pair_id: int):
    pair = get_pair(pair_id)
    if pair is None:
        flash(_("Pair not found."), "danger")
        return redirect(url_for("admin_pairs.pairs"))
    before = _snapshot(pair)
    toggle_pair(pair)
    action = "pair_activated" if pair.is_active else "pair_archived"
    record_audit(
        current_user,
        action,
        "pair",
        pair.id,
        before_data=before,
        after_data=_snapshot(pair),
    )
    db.session.commit()
    flash(_("Pair status updated."), "success")
    return redirect(url_for("admin_pairs.pairs"))
