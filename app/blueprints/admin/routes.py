from __future__ import annotations

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_babel import gettext as _
from flask_login import current_user, login_required
from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload
from wtforms import SelectChoice

from app.blueprints.admin.forms import UserForm
from app.extensions import db
from app.models import (
    AuditLog,
    Location,
    Match,
    Player,
    Role,
    Team,
    Tournament,
    User,
    Venue,
)
from app.services.audit import record_audit
from app.services.users import (
    count_active_admins,
    count_active_superadmins,
    create_user,
    update_user,
    user_snapshot,
)
from app.utils.auth import roles_required, superadmin_required

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


def _role_choices():
    roles = db.session.scalars(
        select(Role).where(Role.name != "super_admin").order_by(Role.name)
    ).all()
    return [SelectChoice(str(role.id), role.name.replace("_", " ").title()) for role in roles]


def _role_names(role_ids):
    if not role_ids:
        return ()
    roles = db.session.scalars(select(Role).where(Role.id.in_(role_ids))).all()
    return tuple(role.name for role in roles)


def _would_remove_last_admin(
    user: User, new_is_active: bool, new_is_superadmin: bool, new_role_names: tuple[str, ...]
) -> bool:
    if not user.is_active:
        return False
    if (
        user.is_superadmin
        and count_active_superadmins() <= 1
        and (not new_is_active or not new_is_superadmin)
    ):
        return True
    return (
        not user.is_superadmin
        and "admin" in user.role_names
        and count_active_admins() <= 1
        and (not new_is_active or "admin" not in new_role_names)
    )


@admin_bp.get("/")
@login_required
@roles_required("admin")
def dashboard():
    stats = {
        "total_users": int(db.session.scalar(select(func.count(User.id))) or 0),
        "active_users": int(
            db.session.scalar(select(func.count(User.id)).where(User.is_active.is_(True))) or 0
        ),
        "admin_users": count_active_admins(),
        "audit_events": int(db.session.scalar(select(func.count(AuditLog.id))) or 0),
        "total_teams": int(db.session.scalar(select(func.count(Team.id))) or 0),
        "total_players": int(db.session.scalar(select(func.count(Player.id))) or 0),
        "total_venues": int(db.session.scalar(select(func.count(Venue.id))) or 0),
        "total_locations": int(db.session.scalar(select(func.count(Location.id))) or 0),
        "total_tournaments": int(db.session.scalar(select(func.count(Tournament.id))) or 0),
        "total_matches": int(db.session.scalar(select(func.count(Match.id))) or 0),
        "live_matches": int(
            db.session.scalar(
                select(func.count(Match.id)).where(Match.status.in_(("live", "paused", "interval")))
            )
            or 0
        ),
        "upcoming_tournaments": int(
            db.session.scalar(
                select(func.count(Tournament.id)).where(
                    Tournament.status.in_(("registration_open", "upcoming"))
                )
            )
            or 0
        ),
    }
    recent = db.session.scalars(
        select(AuditLog).order_by(AuditLog.created_at.desc()).limit(8)
    ).all()
    return render_template("admin/dashboard.html", stats=stats, recent=recent)


@admin_bp.get("/users")
@login_required
@superadmin_required
def users():
    q = request.args.get("q", "").strip()
    role_name = request.args.get("role", "").strip()
    active = request.args.get("active", "").strip()

    stmt = select(User).options(selectinload(User.roles)).order_by(User.username)
    if q:
        pattern = f"%{q}%"
        stmt = stmt.where(
            or_(
                User.username.ilike(pattern),
                User.email.ilike(pattern),
                User.full_name.ilike(pattern),
            )
        )
    if role_name == "super_admin":
        stmt = stmt.where(User.is_superadmin.is_(True))
    elif role_name:
        stmt = stmt.join(User.roles).where(Role.name == role_name)
    if active in {"1", "0"}:
        stmt = stmt.where(User.is_active.is_(active == "1"))

    pagination = db.paginate(
        stmt,
        page=request.args.get("page", 1, type=int),
        per_page=15,
        error_out=False,
    )
    roles = db.session.scalars(select(Role).order_by(Role.name)).all()
    return render_template(
        "admin/users/list.html",
        pagination=pagination,
        roles=roles,
        filters={"q": q, "role": role_name, "active": active},
    )


@admin_bp.route("/users/new", methods=["GET", "POST"])
@login_required
@superadmin_required
def user_new():
    form = UserForm()
    form.roles.choices = _role_choices()

    if form.validate_on_submit():
        if form.is_superadmin.data and not current_user.is_superadmin:
            abort(403)
        try:
            user = create_user(
                username=form.username.data,
                email=form.email.data,
                full_name=form.full_name.data,
                password=form.password.data,
                role_names=_role_names(form.roles.data),
                phone=form.phone.data,
                locale=form.locale.data,
                is_active=form.is_active.data,
                is_superadmin=form.is_superadmin.data,
            )
        except ValueError as error:
            flash(str(error), "danger")
        else:
            record_audit(
                current_user,
                "user_created",
                "user",
                user.id,
                after_data=user_snapshot(user),
            )
            db.session.commit()
            flash(_("User created."), "success")
            return redirect(url_for("admin.users"))

    return render_template("admin/users/form.html", form=form, user=None)


@admin_bp.route("/users/<int:user_id>/edit", methods=["GET", "POST"])
@login_required
@superadmin_required
def user_edit(user_id: int):
    user = db.get_or_404(User, user_id)
    if user.is_superadmin and not current_user.is_superadmin:
        abort(403)

    form = UserForm(obj=user, user=user)
    form.roles.choices = _role_choices()

    if form.validate_on_submit():
        if form.is_superadmin.data and not current_user.is_superadmin:
            abort(403)
        if user.id == current_user.id and not form.is_active.data:
            flash(_("You cannot deactivate your own account."), "danger")
            return render_template("admin/users/form.html", form=form, user=user)

        new_role_names = _role_names(form.roles.data)
        if _would_remove_last_admin(
            user, form.is_active.data, form.is_superadmin.data, new_role_names
        ):
            flash(_("At least one active administrator is required."), "danger")
            return render_template("admin/users/form.html", form=form, user=user)

        before = user_snapshot(user)
        try:
            update_user(
                user,
                username=form.username.data,
                email=form.email.data,
                full_name=form.full_name.data,
                role_names=new_role_names,
                phone=form.phone.data,
                locale=form.locale.data,
                is_active=form.is_active.data,
                is_superadmin=form.is_superadmin.data,
                password=form.password.data,
            )
        except ValueError as error:
            flash(str(error), "danger")
        else:
            record_audit(
                current_user,
                "user_updated",
                "user",
                user.id,
                before_data=before,
                after_data=user_snapshot(user),
            )
            db.session.commit()
            flash(_("User updated."), "success")
            return redirect(url_for("admin.users"))

    return render_template("admin/users/form.html", form=form, user=user)


@admin_bp.post("/users/<int:user_id>/toggle-active")
@login_required
@superadmin_required
def user_toggle_active(user_id: int):
    user = db.get_or_404(User, user_id)
    if user.id == current_user.id:
        flash(_("You cannot change your own access."), "danger")
        return redirect(url_for("admin.users"))
    if user.is_superadmin and not current_user.is_superadmin:
        abort(403)

    if user.is_active:
        if user.is_superadmin and count_active_superadmins() <= 1:
            flash(_("At least one active super admin is required."), "danger")
            return redirect(url_for("admin.users"))
        if not user.is_superadmin and "admin" in user.role_names and count_active_admins() <= 1:
            flash(_("At least one active administrator is required."), "danger")
            return redirect(url_for("admin.users"))

    before = user_snapshot(user)
    user.is_active = not user.is_active
    action = "user_activated" if user.is_active else "user_deactivated"
    record_audit(
        current_user,
        action,
        "user",
        user.id,
        before_data=before,
        after_data=user_snapshot(user),
    )
    db.session.commit()
    flash(_("User access updated."), "success")
    return redirect(url_for("admin.users"))


@admin_bp.get("/audit")
@login_required
@roles_required("admin")
def audit_log():
    action = request.args.get("action", "").strip()
    entity_type = request.args.get("entity_type", "").strip()

    stmt = select(AuditLog).order_by(AuditLog.created_at.desc())
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)

    pagination = db.paginate(
        stmt,
        page=request.args.get("page", 1, type=int),
        per_page=25,
        error_out=False,
    )
    actions = db.session.scalars(select(AuditLog.action).distinct().order_by(AuditLog.action)).all()
    entity_types = db.session.scalars(
        select(AuditLog.entity_type).distinct().order_by(AuditLog.entity_type)
    ).all()
    return render_template(
        "admin/audit/list.html",
        pagination=pagination,
        actions=actions,
        entity_types=entity_types,
        filters={"action": action, "entity_type": entity_type},
    )
