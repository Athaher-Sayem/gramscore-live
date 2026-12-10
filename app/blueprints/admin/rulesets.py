from __future__ import annotations

import json

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_babel import gettext as _
from flask_login import current_user, login_required
from sqlalchemy import select

from app.blueprints.admin.community_forms import select_choices
from app.blueprints.admin.tournament_forms import RulesetForm
from app.extensions import db
from app.models import Ruleset, Sport
from app.services.audit import record_audit
from app.services.scoring.rules import (
    DEFAULT_RULESETS,
    create_ruleset,
    list_rulesets,
    update_ruleset,
)
from app.services.sports import sport_choices
from app.utils.auth import roles_required

rulesets_bp = Blueprint("admin_rulesets", __name__, url_prefix="/admin/rulesets")


def _set_sport_choices(form: RulesetForm) -> None:
    form.sport_id.choices = select_choices(sport_choices(active_only=False), "— Select sport —")


def _snapshot(ruleset: Ruleset) -> dict:
    return {
        "id": ruleset.id,
        "sport_id": ruleset.sport_id,
        "name": ruleset.name,
        "version": ruleset.version,
        "is_default": ruleset.is_default,
    }


@rulesets_bp.get("/")
@login_required
@roles_required("admin")
def rulesets():
    return render_template("admin/rulesets/list.html", rulesets=list_rulesets())


@rulesets_bp.route("/new", methods=["GET", "POST"])
@login_required
@roles_required("admin")
def new():
    form = RulesetForm()
    _set_sport_choices(form)
    if not form.is_submitted():
        sport_id = request.args.get("sport", type=int)
        sport = db.session.get(Sport, sport_id) if sport_id else None
        if sport is None:
            sport = db.session.scalar(select(Sport).order_by(Sport.sort_order))
        if sport is not None:
            form.sport_id.data = sport.id
            presets = DEFAULT_RULESETS.get(sport.code)
            if presets:
                form.config_json.data = json.dumps(presets[0][1], indent=2)
    if form.validate_on_submit():
        try:
            config = json.loads(form.config_json.data)
        except json.JSONDecodeError as error:
            flash(_("Rules JSON is not valid: %(error)s", error=str(error)), "danger")
        else:
            try:
                ruleset = create_ruleset(
                    sport_id=form.sport_id.data,
                    name=form.name.data,
                    version=form.version.data,
                    config=config,
                    is_default=form.is_default.data,
                    created_by_id=current_user.id,
                )
            except ValueError as error:
                db.session.rollback()
                flash(str(error), "danger")
            else:
                record_audit(
                    current_user,
                    "ruleset_created",
                    "ruleset",
                    ruleset.id,
                    after_data=_snapshot(ruleset),
                )
                db.session.commit()
                flash(_("Ruleset created."), "success")
                return redirect(url_for("admin_rulesets.rulesets"))
    return render_template("admin/rulesets/form.html", form=form, ruleset=None)


@rulesets_bp.route("/<int:ruleset_id>/edit", methods=["GET", "POST"])
@login_required
@roles_required("admin")
def edit(ruleset_id: int):
    ruleset = db.session.get(Ruleset, ruleset_id)
    if ruleset is None:
        flash(_("Ruleset not found."), "danger")
        return redirect(url_for("admin_rulesets.rulesets"))
    form = RulesetForm(obj=ruleset)
    _set_sport_choices(form)
    if not form.is_submitted():
        form.config_json.data = json.dumps(ruleset.config, indent=2)
    if form.validate_on_submit():
        try:
            config = json.loads(form.config_json.data)
        except json.JSONDecodeError as error:
            flash(_("Rules JSON is not valid: %(error)s", error=str(error)), "danger")
        else:
            before = _snapshot(ruleset)
            try:
                update_ruleset(
                    ruleset,
                    name=form.name.data,
                    version=form.version.data,
                    config=config,
                    is_default=form.is_default.data,
                )
            except ValueError as error:
                db.session.rollback()
                flash(str(error), "danger")
            else:
                record_audit(
                    current_user,
                    "ruleset_updated",
                    "ruleset",
                    ruleset.id,
                    before_data=before,
                    after_data=_snapshot(ruleset),
                )
                db.session.commit()
                flash(_("Ruleset updated."), "success")
                return redirect(url_for("admin_rulesets.rulesets"))
    return render_template("admin/rulesets/form.html", form=form, ruleset=ruleset)
