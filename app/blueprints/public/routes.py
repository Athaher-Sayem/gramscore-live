from flask import (
    Blueprint,
    abort,
    current_app,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from app.utils.http import is_safe_next

public_bp = Blueprint("public", __name__)


@public_bp.get("/")
def home():
    return render_template("public/home.html")


@public_bp.get("/language/<locale>")
def set_language(locale: str):
    if locale not in current_app.config["BABEL_SUPPORTED_LOCALES"]:
        abort(404)
    session["locale"] = locale
    next_url = request.args.get("next", "")
    if not is_safe_next(next_url):
        next_url = url_for("public.home")
    return redirect(next_url)
