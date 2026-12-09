import pytest
from app.extensions import db
from app.models import Ruleset
from app.services.scoring.rules import (
    BadmintonRules,
    FootballRules,
    create_ruleset,
    seed_rulesets,
    validate_ruleset_config,
)
from sqlalchemy import func, select


def test_football_rules_validate_and_return_a_dict():
    config = FootballRules().model_dump()

    validated = validate_ruleset_config("football", config)

    assert validated["players_per_side"] == 11
    assert validated["period_minutes"] == 45


def test_rules_reject_unknown_fields():
    with pytest.raises(ValueError):
        validate_ruleset_config("football", {"unknown_setting": True})


def test_badminton_15_point_preset_is_valid():
    config = BadmintonRules(
        points_to_win=15, max_points=21, interval_at=8, change_ends_at=8
    ).model_dump()

    validated = validate_ruleset_config("badminton", config)

    assert validated["points_to_win"] == 15
    assert validated["max_points"] == 21


def test_seed_rulesets_is_idempotent(sports, app):
    with app.app_context():
        first_count = db.session.scalar(select(func.count(Ruleset.id)))
        seed_rulesets()
        db.session.commit()
        second_count = db.session.scalar(select(func.count(Ruleset.id)))

        assert first_count == second_count
        assert first_count >= 9


def test_create_ruleset_marks_one_default(sports, app):
    with app.app_context():
        ruleset = create_ruleset(
            sport_id=sports["football"],
            name="Custom Football",
            version=2,
            config=FootballRules(period_minutes=30).model_dump(),
            is_default=True,
        )
        db.session.commit()

        defaults = db.session.scalars(
            select(Ruleset).where(
                Ruleset.sport_id == sports["football"],
                Ruleset.is_default.is_(True),
            )
        ).all()
        assert [item.id for item in defaults] == [ruleset.id]
