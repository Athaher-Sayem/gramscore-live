from flask import (
    Blueprint,
    abort,
    current_app,
    make_response,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from app.services import public
from app.services.standings import compute_standings
from app.utils.http import is_safe_next
from app.utils.i18n import get_locale

public_bp = Blueprint("public", __name__)


@public_bp.app_context_processor
def score_helpers():
    return {
        "side_score": public.side_score,
        "result_text": public.result_text,
        "status_labels": public.STATUS_LABELS,
        "live_statuses": public.LIVE_STATUSES,
    }


def _fresh(response):
    """Let the browser ask again every time, and answer 304 when nothing changed."""
    response.headers["Cache-Control"] = "no-cache"
    response.headers["Vary"] = "Cookie"
    return response.make_conditional(request)


@public_bp.get("/")
def home():
    return render_template(
        "public/home.html",
        live=public.live_matches(),
        upcoming=public.upcoming_matches(),
        results=public.recent_results(),
    )


@public_bp.get("/live")
def live_list():
    """The "Live now" block alone, fetched again by open home pages."""
    response = make_response(render_template("public/_live_list.html", live=public.live_matches()))
    response.add_etag()
    return _fresh(response)


@public_bp.get("/tournaments")
def tournaments():
    return render_template(
        "public/tournaments.html",
        tournaments=public.public_tournaments(),
        tournament_status_labels=public.TOURNAMENT_STATUS_LABELS,
    )


@public_bp.get("/tournaments/<slug>")
def tournament(slug: str):
    item = public.public_tournament(slug)
    if item is None:
        abort(404)
    standings = compute_standings(item) if item.format != "knockout" else []
    groups = sorted({row["group"] for row in standings if row["group"]})
    tables = (
        [(group, [row for row in standings if row["group"] == group]) for group in groups]
        if groups
        else [(None, standings)]
    )
    return render_template(
        "public/tournament.html",
        tournament=item,
        matches=public.tournament_matches(item),
        tables=[table for table in tables if table[1]],
        status_label=public.TOURNAMENT_STATUS_LABELS.get(item.status, item.status),
        format_label=public.FORMAT_LABELS.get(item.format, item.format),
    )


@public_bp.get("/matches/<slug>")
def match(slug: str):
    item = public.public_match(slug)
    if item is None:
        abort(404)
    return render_template(
        "public/match.html",
        match=item,
        detail=public.match_detail(item),
        poll=public.poll_seconds(item),
    )


@public_bp.get("/matches/<slug>/live")
def match_live(slug: str):
    """The score part of a match page, fetched again while the match is on."""
    item = public.public_match(slug)
    if item is None:
        abort(404)
    etag = f"{item.id}-{item.version}-{item.updated_at.timestamp()}-{get_locale()}"
    if request.if_none_match.contains(etag):
        response = make_response("", 304)
    else:
        response = make_response(
            render_template(
                "public/_match_live.html",
                match=item,
                detail=public.match_detail(item),
                poll=public.poll_seconds(item),
            )
        )
    response.set_etag(etag)
    return _fresh(response)


@public_bp.get("/language/<locale>")
def set_language(locale: str):
    if locale not in current_app.config["BABEL_SUPPORTED_LOCALES"]:
        abort(404)
    session["locale"] = locale
    next_url = request.args.get("next", "")
    if not is_safe_next(next_url):
        next_url = url_for("public.home")
    return redirect(next_url)
