from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, url_for
from flask_babel import gettext as _
from flask_login import current_user, login_required

from app.blueprints.admin.community_forms import CategoryForm, SportForm, select_choices
from app.extensions import db
from app.models import Sport, SportCategory
from app.services.audit import record_audit
from app.services.sports import (
    create_category,
    list_sports,
    seed_sports,
    sport_choices,
    update_category,
    update_sport,
)
from app.utils.auth import roles_required

sports_bp = Blueprint("admin_sports", __name__, url_prefix="/admin/sports")


def _sport_snapshot(sport) -> dict:
    return {
        "id": sport.id,
        "code": sport.code,
        "name": sport.name,
        "sort_order": sport.sort_order,
        "is_active": sport.is_active,
    }


def _category_snapshot(category) -> dict:
    return {
        "id": category.id,
        "sport_id": category.sport_id,
        "name": category.name,
        "participant_type": category.participant_type,
        "default_players_per_side": category.default_players_per_side,
        "is_active": category.is_active,
    }


@sports_bp.get("/")
@login_required
@roles_required("admin")
def sports():
    return render_template("admin/sports/list.html", sports=list_sports())


@sports_bp.post("/seed")
@login_required
@roles_required("admin")
def seed():
    seed_sports()
    db.session.commit()
    flash(_("Default sports and categories seeded."), "success")
    return redirect(url_for("admin_sports.sports"))


@sports_bp.route("/<int:sport_id>/edit", methods=["GET", "POST"])
@login_required
@roles_required("admin")
def edit(sport_id: int):
    sport = db.get_or_404(Sport, sport_id)
    form = SportForm(obj=sport)
    if form.validate_on_submit():
        before = _sport_snapshot(sport)
        update_sport(
            sport,
            name=form.name.data,
            name_bn=form.name_bn.data,
            sort_order=form.sort_order.data or 0,
            is_active=form.is_active.data,
        )
        record_audit(
            current_user,
            "sport_updated",
            "sport",
            sport.id,
            before_data=before,
            after_data=_sport_snapshot(sport),
        )
        db.session.commit()
        flash(_("Sport updated."), "success")
        return redirect(url_for("admin_sports.sports"))
    return render_template("admin/sports/form.html", form=form, sport=sport)


@sports_bp.route("/categories/new", methods=["GET", "POST"])
@login_required
@roles_required("admin")
def category_new():
    form = CategoryForm()
    form.sport_id.choices = select_choices(sport_choices(active_only=False), "— Select sport —")
    if form.validate_on_submit():
        try:
            category = create_category(
                sport_id=form.sport_id.data,
                name=form.name.data,
                name_bn=form.name_bn.data,
                participant_type=form.participant_type.data,
                default_players_per_side=form.default_players_per_side.data,
                sort_order=form.sort_order.data or 0,
                is_active=form.is_active.data,
            )
        except ValueError as error:
            flash(str(error), "danger")
        else:
            record_audit(
                current_user,
                "category_created",
                "sport_category",
                category.id,
                after_data=_category_snapshot(category),
            )
            db.session.commit()
            flash(_("Category created."), "success")
            return redirect(url_for("admin_sports.sports"))
    return render_template("admin/sports/category_form.html", form=form, category=None)


@sports_bp.route("/categories/<int:category_id>/edit", methods=["GET", "POST"])
@login_required
@roles_required("admin")
def category_edit(category_id: int):
    category = db.get_or_404(SportCategory, category_id)
    form = CategoryForm(obj=category)
    form.sport_id.choices = select_choices(sport_choices(active_only=False), "— Select sport —")
    if form.validate_on_submit():
        before = _category_snapshot(category)
        try:
            update_category(
                category,
                name=form.name.data,
                name_bn=form.name_bn.data,
                participant_type=form.participant_type.data,
                default_players_per_side=form.default_players_per_side.data,
                sort_order=form.sort_order.data or 0,
                is_active=form.is_active.data,
            )
        except ValueError as error:
            flash(str(error), "danger")
        else:
            record_audit(
                current_user,
                "category_updated",
                "sport_category",
                category.id,
                before_data=before,
                after_data=_category_snapshot(category),
            )
            db.session.commit()
            flash(_("Category updated."), "success")
            return redirect(url_for("admin_sports.sports"))
    return render_template("admin/sports/category_form.html", form=form, category=category)
