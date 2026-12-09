from __future__ import annotations

from app.extensions import db
from app.models import Ruleset, Sport
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy import select


class FootballRules(BaseModel):
    model_config = ConfigDict(extra="forbid")

    players_per_side: int = Field(11, ge=3, le=15)
    periods: int = Field(2, ge=1, le=4)
    period_minutes: int = Field(45, ge=1, le=120)
    half_time_minutes: int = Field(15, ge=0, le=30)
    extra_time_periods: int = Field(0, ge=0, le=2)
    extra_time_minutes: int = Field(15, ge=1, le=30)
    penalty_shootout: bool = False
    substitutions_allowed: int = Field(5, ge=0, le=12)
    substitution_windows: int = Field(3, ge=0, le=10)
    max_substitutes: int = Field(7, ge=0, le=20)
    stoppage_time: bool = True


class CricketRules(BaseModel):
    model_config = ConfigDict(extra="forbid")

    overs: int = Field(20, ge=1, le=100)
    balls_per_over: int = Field(6, ge=1, le=12)
    wickets: int = Field(10, ge=1, le=10)
    players_per_side: int = Field(11, ge=2, le=15)
    innings: int = Field(2, ge=1, le=2)
    wide_penalty: int = Field(1, ge=0, le=5)
    no_ball_penalty: int = Field(1, ge=0, le=5)
    free_hit: bool = True
    bowler_max_overs: int = Field(4, ge=1, le=50)
    four_runs: int = Field(4, ge=1, le=6)
    six_runs: int = Field(6, ge=1, le=10)
    wide_counts_as_ball: bool = False
    no_ball_counts_as_ball: bool = False


class BadmintonRules(BaseModel):
    model_config = ConfigDict(extra="forbid")

    best_of: int = Field(3, ge=1, le=5)
    points_to_win: int = Field(21, ge=5, le=30)
    win_by: int = Field(2, ge=1, le=5)
    max_points: int = Field(30, ge=5, le=50)
    interval_at: int = Field(11, ge=1, le=30)
    change_ends_at: int = Field(11, ge=1, le=30)
    game_interval_seconds: int = Field(120, ge=0, le=300)
    mid_game_interval_seconds: int = Field(60, ge=0, le=300)
    service_tracking: bool = True

    @model_validator(mode="after")
    def validate_cap(self):
        if self.max_points < self.points_to_win + self.win_by - 1:
            raise ValueError("The maximum score is too low for the target and margin.")
        return self


RULESET_MODELS = {
    "football": FootballRules,
    "cricket": CricketRules,
    "badminton": BadmintonRules,
}


def validate_ruleset_config(sport_code: str, config: dict) -> dict:
    model = RULESET_MODELS.get(sport_code)
    if model is None:
        raise ValueError("This sport does not have a scoring ruleset yet.")
    try:
        return model.model_validate(config).model_dump()
    except ValidationError as error:
        raise ValueError(str(error)) from error


DEFAULT_RULESETS = {
    "football": (
        ("11-a-side", FootballRules().model_dump()),
        (
            "5-a-side",
            FootballRules(
                players_per_side=5,
                period_minutes=20,
                half_time_minutes=5,
                substitutions_allowed=5,
                max_substitutes=5,
            ).model_dump(),
        ),
        (
            "7-a-side",
            FootballRules(
                players_per_side=7,
                period_minutes=25,
                half_time_minutes=10,
                substitutions_allowed=5,
                max_substitutes=5,
            ).model_dump(),
        ),
    ),
    "cricket": (
        ("T20", CricketRules(overs=20, bowler_max_overs=4).model_dump()),
        ("T10", CricketRules(overs=10, bowler_max_overs=2).model_dump()),
        ("T12", CricketRules(overs=12, bowler_max_overs=3).model_dump()),
        ("Custom 20", CricketRules(overs=20, bowler_max_overs=4).model_dump()),
    ),
    "badminton": (
        ("3x21", BadmintonRules().model_dump()),
        (
            "3x15",
            BadmintonRules(
                points_to_win=15,
                max_points=21,
                interval_at=8,
                change_ends_at=8,
            ).model_dump(),
        ),
    ),
}


def seed_rulesets() -> None:
    for sport_code, presets in DEFAULT_RULESETS.items():
        sport = db.session.scalar(select(Sport).where(Sport.code == sport_code))
        if sport is None:
            continue
        existing = {
            (ruleset.name, ruleset.version)
            for ruleset in db.session.scalars(
                select(Ruleset).where(Ruleset.sport_id == sport.id)
            ).all()
        }
        has_default = db.session.scalar(
            select(Ruleset.id).where(Ruleset.sport_id == sport.id, Ruleset.is_default.is_(True))
        )
        for index, (name, config) in enumerate(presets):
            if (name, 1) in existing:
                continue
            db.session.add(
                Ruleset(
                    sport_id=sport.id,
                    name=name,
                    version=1,
                    config=config,
                    is_default=(index == 0 and has_default is None),
                )
            )
    db.session.flush()


def list_rulesets():
    return db.session.scalars(
        select(Ruleset).order_by(Ruleset.sport_id, Ruleset.name, Ruleset.version)
    ).all()


def create_ruleset(
    *,
    sport_id: int,
    name: str,
    version: int,
    config: dict,
    is_default: bool = False,
    created_by_id: int | None = None,
) -> Ruleset:
    sport = db.session.get(Sport, sport_id)
    if sport is None:
        raise ValueError("Select a valid sport.")
    if not name.strip():
        raise ValueError("Ruleset name is required.")
    if version < 1:
        raise ValueError("Version must be at least 1.")
    validated = validate_ruleset_config(sport.code, config)
    existing = db.session.scalar(
        select(Ruleset).where(
            Ruleset.sport_id == sport.id,
            Ruleset.name == name.strip(),
            Ruleset.version == version,
        )
    )
    if existing is not None:
        raise ValueError("A ruleset with this name and version already exists.")
    if is_default:
        for other in db.session.scalars(
            select(Ruleset).where(Ruleset.sport_id == sport.id, Ruleset.is_default.is_(True))
        ).all():
            other.is_default = False
    ruleset = Ruleset(
        sport_id=sport.id,
        name=name.strip(),
        version=version,
        config=validated,
        is_default=is_default,
        created_by_id=created_by_id,
    )
    db.session.add(ruleset)
    db.session.flush()
    return ruleset


def update_ruleset(
    ruleset: Ruleset,
    *,
    name: str,
    version: int,
    config: dict,
    is_default: bool,
) -> Ruleset:
    if not name.strip():
        raise ValueError("Ruleset name is required.")
    if version < 1:
        raise ValueError("Version must be at least 1.")
    validated = validate_ruleset_config(ruleset.sport.code, config)
    duplicate = db.session.scalar(
        select(Ruleset).where(
            Ruleset.sport_id == ruleset.sport_id,
            Ruleset.name == name.strip(),
            Ruleset.version == version,
            Ruleset.id != ruleset.id,
        )
    )
    if duplicate is not None:
        raise ValueError("A ruleset with this name and version already exists.")
    if is_default:
        for other in db.session.scalars(
            select(Ruleset).where(
                Ruleset.sport_id == ruleset.sport_id,
                Ruleset.is_default.is_(True),
                Ruleset.id != ruleset.id,
            )
        ).all():
            other.is_default = False
    ruleset.name = name.strip()
    ruleset.version = version
    ruleset.config = validated
    ruleset.is_default = is_default
    db.session.flush()
    return ruleset


def ruleset_choices(sport_id: int | None = None):
    stmt = select(Ruleset).order_by(Ruleset.sport_id, Ruleset.name, Ruleset.version)
    if sport_id:
        stmt = stmt.where(Ruleset.sport_id == sport_id)
    return [
        (
            ruleset.id,
            f"{ruleset.sport.name} — {ruleset.name} v{ruleset.version}",
        )
        for ruleset in db.session.scalars(stmt).all()
    ]
