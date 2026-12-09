from __future__ import annotations

from app.extensions import db
from app.models import Sport, SportCategory
from app.models.sport import PARTICIPANT_TYPES
from sqlalchemy import func, select

DEFAULT_SPORTS = (
    {
        "code": "football",
        "name": "Football",
        "name_bn": "ফুটবল",
        "icon": "football",
        "sort_order": 1,
        "categories": (
            ("Open Football", "ওপেন ফুটবল", "team", 11),
            ("5-a-side", "৫-এ-সাইড", "team", 5),
            ("7-a-side", "৭-এ-সাইড", "team", 7),
            ("11-a-side", "১১-এ-সাইড", "team", 11),
            ("School Football", "স্কুল ফুটবল", "team", 11),
            ("Under-16 Football", "অনূর্ধ্ব-১৬ ফুটবল", "team", 11),
        ),
    },
    {
        "code": "cricket",
        "name": "Cricket",
        "name_bn": "ক্রিকেট",
        "icon": "cricket",
        "sort_order": 2,
        "categories": (
            ("Tennis Ball Cricket", "টেনিস বল ক্রিকেট", "team", 11),
            ("Hard Ball Cricket", "হার্ড বল ক্রিকেট", "team", 11),
            ("T10", "টি১০", "team", 11),
            ("T12", "টি১২", "team", 11),
            ("T20", "টি২০", "team", 11),
            ("Custom Overs", "কাস্টম ওভার", "team", 11),
        ),
    },
    {
        "code": "badminton",
        "name": "Badminton",
        "name_bn": "ব্যাডমিন্টন",
        "icon": "badminton",
        "sort_order": 3,
        "categories": (
            ("Men's Singles", "পুরুষ একক", "individual", 1),
            ("Women's Singles", "মহিলা একক", "individual", 1),
            ("Men's Doubles", "পুরুষ দ্বৈত", "pair", 2),
            ("Women's Doubles", "মহিলা দ্বৈত", "pair", 2),
            ("Mixed Doubles", "মিশ্র দ্বৈত", "pair", 2),
            ("Open Singles", "ওপেন একক", "individual", 1),
            ("Open Doubles", "ওপেন দ্বৈত", "pair", 2),
        ),
    },
)


def seed_sports() -> None:
    for data in DEFAULT_SPORTS:
        sport = db.session.scalar(select(Sport).where(Sport.code == data["code"]))
        if sport is None:
            sport = Sport(
                code=data["code"],
                name=data["name"],
                name_bn=data["name_bn"],
                icon=data["icon"],
                sort_order=data["sort_order"],
            )
            db.session.add(sport)
            db.session.flush()

        existing = {
            category.name
            for category in db.session.scalars(
                select(SportCategory).where(SportCategory.sport_id == sport.id)
            ).all()
        }
        for order, (name, name_bn, participant_type, players) in enumerate(
            data["categories"], start=1
        ):
            if name in existing:
                continue
            db.session.add(
                SportCategory(
                    sport_id=sport.id,
                    name=name,
                    name_bn=name_bn,
                    participant_type=participant_type,
                    default_players_per_side=players,
                    sort_order=order,
                )
            )
    db.session.flush()


def update_sport(
    sport: Sport,
    *,
    name: str,
    name_bn: str | None,
    sort_order: int,
    is_active: bool,
) -> Sport:
    name = name.strip()
    if not name:
        raise ValueError("Sport name is required.")
    sport.name = name
    sport.name_bn = (name_bn or "").strip() or None
    sport.sort_order = sort_order
    sport.is_active = is_active
    db.session.flush()
    return sport


def _validate_category(
    sport_id: int,
    name: str,
    participant_type: str,
    players: int,
    exclude_id: int | None = None,
) -> None:
    name = name.strip()
    if not name:
        raise ValueError("Category name is required.")
    if participant_type not in PARTICIPANT_TYPES:
        raise ValueError("Choose a valid participant type.")
    if players < 1 or players > 30:
        raise ValueError("Players per side must be between 1 and 30.")
    stmt = select(SportCategory).where(
        SportCategory.sport_id == sport_id,
        func.lower(SportCategory.name) == name.lower(),
    )
    if exclude_id is not None:
        stmt = stmt.where(SportCategory.id != exclude_id)
    if db.session.scalar(stmt) is not None:
        raise ValueError("A category with this name already exists for the sport.")


def create_category(
    *,
    sport_id: int,
    name: str,
    name_bn: str | None,
    participant_type: str,
    default_players_per_side: int,
    sort_order: int = 0,
    is_active: bool = True,
) -> SportCategory:
    _validate_category(sport_id, name, participant_type, default_players_per_side)
    category = SportCategory(
        sport_id=sport_id,
        name=name.strip(),
        name_bn=(name_bn or "").strip() or None,
        participant_type=participant_type,
        default_players_per_side=default_players_per_side,
        sort_order=sort_order,
        is_active=is_active,
    )
    db.session.add(category)
    db.session.flush()
    return category


def update_category(
    category: SportCategory,
    *,
    name: str,
    name_bn: str | None,
    participant_type: str,
    default_players_per_side: int,
    sort_order: int = 0,
    is_active: bool = True,
) -> SportCategory:
    _validate_category(
        category.sport_id,
        name,
        participant_type,
        default_players_per_side,
        exclude_id=category.id,
    )
    category.name = name.strip()
    category.name_bn = (name_bn or "").strip() or None
    category.participant_type = participant_type
    category.default_players_per_side = default_players_per_side
    category.sort_order = sort_order
    category.is_active = is_active
    db.session.flush()
    return category


def list_sports():
    return db.session.scalars(select(Sport).order_by(Sport.sort_order, Sport.name)).all()


def sport_choices(active_only: bool = True):
    stmt = select(Sport).order_by(Sport.sort_order, Sport.name)
    if active_only:
        stmt = stmt.where(Sport.is_active.is_(True))
    return [(sport.id, sport.name) for sport in db.session.scalars(stmt).all()]
