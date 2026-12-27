from datetime import date
from uuid import uuid4

import pytest
from app.extensions import db
from app.models import Match, Tournament, User
from app.services import badminton_scoring
from app.services.fixtures import generate_fixtures, update_match
from app.services.players import create_player
from app.services.progression import update_later_rounds
from app.services.scoring.rules import BadmintonRules, create_ruleset
from app.services.tournaments import add_entry, create_tournament
from sqlalchemy import select
from tests.factories import make_user


@pytest.fixture()
def tournament(app, sports, categories, division_id):
    """A badminton singles tournament of the given format, one point per match."""

    def build(format, entries):
        with app.app_context():
            organizer = make_user(username="organizer", roles=("admin",))
            ruleset = create_ruleset(
                sport_id=sports["badminton"],
                name="Quick",
                version=1,
                config=BadmintonRules(
                    best_of=1, points_to_win=5, win_by=1, max_points=5
                ).model_dump(),
            )
            item = create_tournament(
                name="Rounds",
                sport_id=sports["badminton"],
                category_id=categories["Men's Singles"],
                organizer_id=organizer.id,
                location_id=division_id,
                venue_id=None,
                ruleset_id=ruleset.id,
                start_date=date(2026, 12, 20),
                end_date=date(2026, 12, 22),
                format=format,
                status="draft",
            )
            for seed in range(1, entries + 1):
                player = create_player(full_name=f"P{seed}", primary_sport_id=sports["badminton"])
                db.session.flush()
                add_entry(item, entry_type="player", participant_id=player.id, seed=seed)
            db.session.flush()
            db.session.expire(item, ["entries"])
            generate_fixtures(item, organizer.id)
            db.session.commit()
            return item.id

    return build


def _matches(tournament_id):
    return db.session.scalars(
        select(Match).where(Match.tournament_id == tournament_id).order_by(Match.bracket_position)
    ).all()


def _names(match):
    return [side.display_name_snapshot for side in match.sides]


def _play(match, winner):
    actor = db.session.scalar(select(User).where(User.username == "organizer"))
    players = {s: badminton_scoring.side_players(match, s)[0].id for s in "AB"}
    badminton_scoring.setup_match(
        match,
        first_server_side="A",
        first_server_player_id=players["A"],
        first_receiver_player_id=players["B"],
    )
    db.session.commit()
    while match.status != "completed":
        badminton_scoring.record_rally(
            match.id,
            actor=actor,
            scoring_side=winner,
            client_uuid=str(uuid4()),
            expected_version=match.version,
        )
    return actor


def _undo(match, actor):
    badminton_scoring.undo_last_event(
        match.id,
        actor=actor,
        reason="mistake",
        client_uuid=str(uuid4()),
        expected_version=match.version,
    )


def test_knockout_winners_reach_the_final(app, tournament):
    tournament_id = tournament("knockout", 4)
    with app.app_context():
        semi_one, semi_two, final = _matches(tournament_id)
        assert all(name.startswith("Winner of") for name in _names(final))
        winner_one = _names(semi_one)[1]
        winner_two = _names(semi_two)[0]
        _play(semi_one, "B")
        _play(semi_two, "A")
        assert _names(final) == [winner_one, winner_two]
        assert all(side.entry_id for side in final.sides)


def test_undoing_the_result_takes_the_team_out_again(app, tournament):
    tournament_id = tournament("knockout", 4)
    with app.app_context():
        semi_one, _semi_two, final = _matches(tournament_id)
        label = _names(final)[0]
        actor = _play(semi_one, "A")
        assert _names(final)[0] != label
        _undo(semi_one, actor)
        assert _names(final)[0] == label
        assert final.side("A").entry_id is None


def test_a_final_that_already_started_is_not_changed(app, tournament):
    tournament_id = tournament("knockout", 4)
    with app.app_context():
        semi_one, semi_two, final = _matches(tournament_id)
        actor = _play(semi_one, "A")
        _play(semi_two, "A")
        names = _names(final)
        final.status = "live"
        db.session.commit()
        _undo(semi_one, actor)
        assert _names(final) == names


def test_a_result_entered_by_an_admin_also_moves_the_winner(app, tournament):
    tournament_id = tournament("knockout", 4)
    with app.app_context():
        semi_one, _semi_two, final = _matches(tournament_id)
        expected = _names(semi_one)[1]
        update_match(
            semi_one, scheduled_at=semi_one.scheduled_at, status="forfeited", winner_side="B"
        )
        db.session.commit()
        assert _names(final)[0] == expected


def test_groups_fill_the_semi_finals_only_when_complete(app, tournament):
    tournament_id = tournament("group_knockout", 6)
    with app.app_context():
        matches = _matches(tournament_id)
        group_a = [match for match in matches if match.group_name == "Group A"]
        semis = [match for match in matches if match.round_name == "Semi-final"]
        # The lower number always wins, so P1 is first and P3 second in Group A.
        for index, match in enumerate(group_a):
            assert _names(semis[0]) == ["Group A winner", "Group B runner-up"], index
            _play(match, "A" if _names(match)[0] < _names(match)[1] else "B")
        assert _names(semis[0]) == ["P1", "Group B runner-up"]
        assert _names(semis[1]) == ["Group B winner", "P3"]

        # Reopening one group match puts the labels back.
        group_a[0].status = "live"
        update_later_rounds(group_a[0])
        assert _names(semis[0])[0] == "Group A winner"
        assert db.session.get(Tournament, tournament_id).name == "Rounds"
