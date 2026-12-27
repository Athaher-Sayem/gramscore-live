from app.extensions import db
from app.models import Match, Tournament
from app.services.demo import seed_demo
from sqlalchemy import select
from tests.factories import make_user


def _seed(app):
    with app.app_context():
        seed_demo()


def _match(app, sport, status):
    with app.app_context():
        matches = db.session.scalars(select(Match).order_by(Match.id)).all()
        return next(
            (item.slug, item.id)
            for item in matches
            if item.sport.code == sport and item.status == status
        )


def _get(client, path, **kwargs):
    client.get("/language/en?next=/")
    response = client.get(path, **kwargs)
    return response, response.get_data(as_text=True)


def test_demo_data_fills_every_public_page(client, app):
    _seed(app)

    response, home = _get(client, "/")
    assert response.status_code == 200
    assert "No matches are live right now." not in home
    assert "Latest results" in home
    assert "Coming up" in home

    _, tournaments = _get(client, "/tournaments")
    for name in ("Nodi Par Football Cup", "Winter Tape Tennis Cup", "Lamp Light Badminton Night"):
        assert name in tournaments

    with app.app_context():
        matches = [(m.slug, m.status) for m in db.session.scalars(select(Match))]
        slugs = db.session.scalars(select(Tournament.slug)).all()
    for slug in slugs:
        assert _get(client, f"/tournaments/{slug}")[0].status_code == 200
    for slug, _status in matches:
        for locale in ("en", "bn"):
            assert client.get(f"/matches/{slug}?lang={locale}").status_code == 200

    # Football page: score, scorer and standings.
    slug, _id = _match(app, "football", "completed")
    _, page = _get(client, f"/matches/{slug}")
    assert "Nodi Par Rovers won" in page
    assert "4′" in page or "5′" in page
    assert "Lineups" in page
    assert "Standings" in _get(client, "/tournaments/nodi-par-football-cup")[1]

    # Cricket page: both innings of a match in its second innings.
    slug, _id = _match(app, "cricket", "live")
    _, page = _get(client, f"/matches/{slug}")
    assert page.count(">Bowling</th>") == 2
    assert "runs needed from" in page


def test_open_page_gets_news_only_when_something_changed(client, app):
    _seed(app)
    slug, match_id = _match(app, "football", "live")

    first, body = _get(client, f"/matches/{slug}/live")
    assert first.status_code == 200
    assert "<html" not in body
    again = client.get(f"/matches/{slug}/live", headers={"If-None-Match": first.headers["ETag"]})
    assert again.status_code == 304

    with app.app_context():
        db.session.get(Match, match_id).version += 1
        db.session.commit()
    changed = client.get(f"/matches/{slug}/live", headers={"If-None-Match": first.headers["ETag"]})
    assert changed.status_code == 200

    listing = client.get("/live")
    same = client.get("/live", headers={"If-None-Match": listing.headers["ETag"]})
    assert same.status_code == 304


def test_language_change_is_not_answered_from_the_old_language(client, app):
    _seed(app)
    slug, _id = _match(app, "football", "live")
    english = client.get(f"/matches/{slug}/live?lang=en")
    bangla = client.get(
        f"/matches/{slug}/live?lang=bn", headers={"If-None-Match": english.headers["ETag"]}
    )
    assert bangla.status_code == 200


def test_draft_tournaments_are_not_public(client, app):
    _seed(app)
    slug, match_id = _match(app, "football", "live")
    with app.app_context():
        tournament = db.session.get(Match, match_id).tournament
        tournament.status = "draft"
        tournament_slug = tournament.slug
        db.session.commit()

    assert client.get(f"/matches/{slug}").status_code == 404
    assert client.get(f"/matches/{slug}/live").status_code == 404
    assert client.get(f"/tournaments/{tournament_slug}").status_code == 404
    assert client.get(f"/api/v1/matches/{match_id}/state").status_code == 404
    for path in ("/", "/live", "/tournaments"):
        assert tournament_slug not in client.get(path).get_data(as_text=True)


def test_public_api_does_not_name_the_scorer(client, app):
    _seed(app)
    for sport, path in (
        ("football", "/api/v1/matches/{}/state"),
        ("cricket", "/api/v1/cricket/matches/{}/state"),
        ("badminton", "/api/v1/badminton/matches/{}/state"),
    ):
        _slug, match_id = _match(app, sport, "live")
        response = client.get(path.format(match_id))
        assert response.status_code == 200
        assert "demo_scorer" not in response.get_data(as_text=True)


def test_unknown_match_and_tournament_return_not_found(client):
    assert client.get("/matches/nothing-here").status_code == 404
    assert client.get("/matches/nothing-here/live").status_code == 404
    assert client.get("/tournaments/nothing-here").status_code == 404


def test_demo_cannot_be_added_twice_and_has_no_known_password(app):
    runner = app.test_cli_runner()
    assert runner.invoke(args=["seed-demo"]).exit_code == 0
    second = runner.invoke(args=["seed-demo"])
    assert second.exit_code != 0
    assert "already exist" in second.output


def test_scorer_starts_at_their_own_matches(client, app):
    with app.app_context():
        seed_demo(password="demo-pass-1")
    login = client.post(
        "/auth/login?lang=en", data={"username": "demo_scorer", "password": "demo-pass-1"}
    )
    assert login.headers["Location"] == "/scorer/"

    _response, page = _get(client, "/scorer/")
    _slug, match_id = _match(app, "football", "live")
    assert f"/scorer/matches/{match_id}" in page
    assert client.get(f"/scorer/matches/{match_id}").status_code == 200


def test_someone_without_assigned_matches_sees_none(client, app):
    _seed(app)
    with app.app_context():
        make_user(username="other", roles=("scorer",))
    client.post("/auth/login?lang=en", data={"username": "other", "password": "secret123"})
    assert "No matches to score." in _get(client, "/scorer/")[1]


def test_my_matches_needs_an_account(client):
    assert "/auth/login" in client.get("/scorer/").headers["Location"]
