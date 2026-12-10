import pytest
from app.services.scoring.cricket import InningsSetup, apply_delivery, new_state, replay

STRIKER = 101
NON_STRIKER = 102
BOWLER = 201
BOWLER_TWO = 202
NEW_BATTER = 103
NEW_BATTER_TWO = 104


def setup(**overrides) -> InningsSetup:
    values = {
        "batting_side": "A",
        "bowling_side": "B",
        "opening_striker_id": STRIKER,
        "opening_non_striker_id": NON_STRIKER,
        "opening_bowler_id": BOWLER,
        "max_overs": 10,
        "max_wickets": 10,
        "balls_per_over": 6,
    }
    values.update(overrides)
    return InningsSetup(**values)


def delivery(**overrides) -> dict:
    values = {
        "batter_id": STRIKER,
        "non_striker_id": NON_STRIKER,
        "bowler_id": BOWLER,
        "runs_batter": 0,
    }
    values.update(overrides)
    return values


def test_new_state_requires_openers():
    state = new_state(setup())
    assert state["status"] == "in_progress"
    assert state["striker_id"] == STRIKER
    assert state["non_striker_id"] == NON_STRIKER
    assert state["bowler_id"] == BOWLER
    assert state["runs"] == 0
    assert state["legal_balls"] == 0


def test_runs_rotate_strike_on_odd_runs():
    state = new_state(setup())
    state = apply_delivery(state, delivery(runs_batter=1))
    assert (state["striker_id"], state["non_striker_id"]) == (NON_STRIKER, STRIKER)

    state = apply_delivery(
        state,
        delivery(
            batter_id=NON_STRIKER,
            non_striker_id=STRIKER,
            runs_batter=2,
        ),
    )
    assert (state["striker_id"], state["non_striker_id"]) == (NON_STRIKER, STRIKER)
    assert state["runs"] == 3


def test_wide_and_no_ball_do_not_count_as_legal_balls():
    state = new_state(setup())
    state = apply_delivery(
        state,
        delivery(
            runs_batter=0,
            extras_type="wide",
            extras_runs=1,
        ),
    )
    assert state["legal_balls"] == 0
    assert state["runs"] == 1
    assert state["wides"] == 1

    state = apply_delivery(
        state,
        delivery(
            runs_batter=2,
            extras_type="no_ball",
            extras_runs=1,
        ),
    )
    assert state["legal_balls"] == 0
    assert state["runs"] == 4
    assert state["no_balls"] == 1

    state = apply_delivery(state, delivery(runs_batter=0))
    assert state["legal_balls"] == 1


def test_byes_and_leg_byes_count_as_legal_balls():
    state = new_state(setup())
    state = apply_delivery(state, delivery(extras_type="bye", extras_runs=2))
    assert state["legal_balls"] == 1
    assert state["byes"] == 2
    assert state["runs"] == 2

    state = apply_delivery(state, delivery(extras_type="leg_bye", extras_runs=1))
    assert state["legal_balls"] == 2
    assert state["leg_byes"] == 1
    assert state["runs"] == 3
    assert state["striker_id"] == NON_STRIKER


def test_penalty_runs_do_not_count_as_a_legal_ball():
    state = new_state(setup())
    state = apply_delivery(state, delivery(extras_type="penalty", extras_runs=5))
    assert state["legal_balls"] == 0
    assert state["runs"] == 5
    assert state["penalty_runs"] == 5


def test_over_completion_swaps_strike_and_clears_bowler():
    state = new_state(setup(max_overs=2))
    for _ in range(6):
        state = apply_delivery(state, delivery(runs_batter=0))

    assert state["legal_balls"] == 6
    assert state["bowler_id"] is None
    assert state["last_bowler_id"] == BOWLER
    assert state["over_number"] == 2
    assert state["ball_in_over"] == 1
    assert state["striker_id"] == NON_STRIKER

    with pytest.raises(ValueError, match="consecutive overs"):
        apply_delivery(
            state,
            delivery(
                batter_id=NON_STRIKER,
                non_striker_id=STRIKER,
                bowler_id=BOWLER,
            ),
        )


def test_wicket_brings_in_a_new_batter_and_credits_the_wicket():
    state = new_state(setup())
    state = apply_delivery(
        state,
        delivery(
            runs_batter=0,
            is_wicket=True,
            wicket_type="bowled",
            dismissed_player_id=STRIKER,
            new_batter_id=NEW_BATTER,
        ),
    )
    assert state["wickets"] == 1
    assert state["striker_id"] == NEW_BATTER
    assert state["non_striker_id"] == NON_STRIKER


def test_last_wicket_does_not_require_an_incoming_batter():
    state = new_state(setup(max_wickets=2))
    state = apply_delivery(
        state,
        delivery(
            is_wicket=True,
            wicket_type="bowled",
            dismissed_player_id=STRIKER,
            new_batter_id=NEW_BATTER,
        ),
    )
    state = apply_delivery(
        state,
        delivery(
            batter_id=NEW_BATTER,
            non_striker_id=NON_STRIKER,
            is_wicket=True,
            wicket_type="bowled",
            dismissed_player_id=NEW_BATTER,
            new_batter_id=None,
        ),
    )
    assert state["wickets"] == 2
    assert state["status"] == "all_out"
    assert state["completed"] is True


def test_retired_hurt_does_not_count_as_a_wicket():
    state = new_state(setup())
    state = apply_delivery(
        state,
        delivery(
            is_wicket=True,
            wicket_type="retired_hurt",
            dismissed_player_id=STRIKER,
            new_batter_id=NEW_BATTER,
        ),
    )
    assert state["wickets"] == 0
    assert state["striker_id"] == NEW_BATTER


def test_innings_ends_when_overs_are_completed():
    state = new_state(setup(max_overs=1))
    for _ in range(6):
        state = apply_delivery(state, delivery())
    assert state["status"] == "overs_completed"
    assert state["completed"] is True


def test_target_reached_completes_the_innings():
    state = new_state(setup(target=5))
    state = apply_delivery(state, delivery(runs_batter=4))
    assert state["completed"] is False
    state = apply_delivery(state, delivery(runs_batter=1))
    assert state["runs"] == 5
    assert state["status"] == "target_reached"
    assert state["completed"] is True


def test_replay_ignores_voided_deliveries():
    deliveries = [
        delivery(runs_batter=2),
        delivery(
            batter_id=STRIKER,
            non_striker_id=NON_STRIKER,
            runs_batter=4,
            is_void=True,
        ),
        delivery(runs_batter=1),
    ]
    state = replay(setup(), deliveries)
    assert state["runs"] == 3
    assert state["legal_balls"] == 2


def test_run_out_of_the_non_striker_keeps_the_striker_at_the_crease():
    state = new_state(setup())
    state = apply_delivery(
        state,
        delivery(
            is_wicket=True,
            wicket_type="run_out",
            dismissed_player_id=NON_STRIKER,
            new_batter_id=NEW_BATTER,
        ),
    )
    assert state["striker_id"] == STRIKER
    assert state["non_striker_id"] == NEW_BATTER
    assert state["wickets"] == 1


def test_wide_cannot_have_batter_runs():
    state = new_state(setup())
    with pytest.raises(ValueError, match="wide cannot have batter runs"):
        apply_delivery(
            state,
            delivery(
                runs_batter=1,
                extras_type="wide",
                extras_runs=1,
            ),
        )


def test_no_ball_with_batter_runs_rotates_strike_correctly():
    state = new_state(setup())
    state = apply_delivery(
        state,
        delivery(
            runs_batter=1,
            extras_type="no_ball",
            extras_runs=1,
        ),
    )
    assert state["runs"] == 2
    assert state["striker_id"] == NON_STRIKER
    assert state["legal_balls"] == 0
