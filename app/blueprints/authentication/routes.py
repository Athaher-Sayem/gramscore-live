from flask import (
    Blueprint,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_babel import gettext as _
from flask_login import current_user, login_required, login_user, logout_user

from app.blueprints.authentication.forms import LoginForm
from app.extensions import db, limiter
from app.services.audit import record_audit
from app.services.users import authenticate
from app.utils.http import is_safe_next

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


def _start_page() -> str:
    """Administrators start at the dashboard, everyone else at the matches they score."""
    if current_user.is_superadmin or current_user.is_admin:
        return url_for("admin.dashboard")
    return url_for("scorer.my_matches")


@auth_bp.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"])
def login():
    if current_user.is_authenticated:
        return redirect(_start_page())

    form = LoginForm()
    if form.validate_on_submit():
        user = authenticate(form.username.data, form.password.data)
        if user is None:
            flash(_("Invalid username or password."), "danger")
        else:
            locale = session.get("locale")
            session.clear()
            if locale:
                session["locale"] = locale
            login_user(user, remember=form.remember.data)
            session.permanent = True
            record_audit(user, "login", "user", user.id)
            db.session.commit()

            next_url = request.args.get("next")
            if not is_safe_next(next_url):
                next_url = _start_page()
            return redirect(next_url)

    return render_template("authentication/login.html", form=form)


@auth_bp.post("/logout")
@login_required
def logout():
    record_audit(current_user, "logout", "user", current_user.id)
    db.session.commit()
    logout_user()
    flash(_("You have been signed out."), "success")
    return redirect(url_for("public.home"))
