from __future__ import annotations

from app.extensions import db
from app.models import Location, Player, Sport
from app.models.player import AGE_CATEGORIES, GENDERS
from app.services.uploads import ImageValidationError, save_image
from app.utils.text import unique_slug
from sqlalchemy import or_, select


def get_player(player_id: int) -> Player | None:
    return db.session.get(Player, player_id)


def _validate_player(
    *,
    full_name: str,
    display_name: str,
    gender: str | None,
    age_category: str | None,
    primary_location_id: int | None,
    primary_sport_id: int | None,
) -> None:
    if not full_name.strip():
        raise ValueError("Player name is required.")
    if not display_name.strip():
        raise ValueError("Display name is required.")
    if gender and gender not in GENDERS:
        raise ValueError("Choose a valid gender option.")
    if age_category and age_category not in AGE_CATEGORIES:
        raise ValueError("Choose a valid age category.")
    if primary_location_id and db.session.get(Location, primary_location_id) is None:
        raise ValueError("The selected location does not exist.")
    if primary_sport_id and db.session.get(Sport, primary_sport_id) is None:
        raise ValueError("The selected sport does not exist.")


def create_player(
    *,
    full_name: str,
    display_name: str | None = None,
    nickname: str | None = None,
    primary_location_id: int | None = None,
    primary_sport_id: int | None = None,
    position: str | None = None,
    gender: str | None = None,
    age_category: str | None = None,
    biography: str | None = None,
    contact_phone: str | None = None,
    contact_email: str | None = None,
    is_public: bool = True,
    is_active: bool = True,
    photo=None,
) -> Player:
    display_name = (display_name or full_name).strip()
    _validate_player(
        full_name=full_name,
        display_name=display_name,
        gender=gender,
        age_category=age_category,
        primary_location_id=primary_location_id,
        primary_sport_id=primary_sport_id,
    )
    try:
        photo_path = save_image(photo, "players")
    except ImageValidationError as error:
        raise ValueError(str(error)) from error

    player = Player(
        full_name=full_name.strip(),
        display_name=display_name,
        nickname=(nickname or "").strip() or None,
        slug=unique_slug(Player, full_name, "player"),
        photo_path=photo_path,
        primary_location_id=primary_location_id,
        primary_sport_id=primary_sport_id,
        position=(position or "").strip() or None,
        gender=gender or None,
        age_category=age_category or None,
        biography=(biography or "").strip() or None,
        contact_phone=(contact_phone or "").strip() or None,
        contact_email=(contact_email or "").strip() or None,
        is_public=is_public,
        is_active=is_active,
    )
    db.session.add(player)
    db.session.flush()
    return player


def update_player(
    player: Player,
    *,
    full_name: str,
    display_name: str | None = None,
    nickname: str | None = None,
    primary_location_id: int | None = None,
    primary_sport_id: int | None = None,
    position: str | None = None,
    gender: str | None = None,
    age_category: str | None = None,
    biography: str | None = None,
    contact_phone: str | None = None,
    contact_email: str | None = None,
    is_public: bool = True,
    is_active: bool = True,
    photo=None,
) -> Player:
    display_name = (display_name or full_name).strip()
    _validate_player(
        full_name=full_name,
        display_name=display_name,
        gender=gender,
        age_category=age_category,
        primary_location_id=primary_location_id,
        primary_sport_id=primary_sport_id,
    )
    if photo is not None and getattr(photo, "filename", ""):
        try:
            player.photo_path = save_image(photo, "players")
        except ImageValidationError as error:
            raise ValueError(str(error)) from error

    player.full_name = full_name.strip()
    player.display_name = display_name
    player.nickname = (nickname or "").strip() or None
    player.slug = unique_slug(Player, full_name, "player", exclude_id=player.id)
    player.primary_location_id = primary_location_id
    player.primary_sport_id = primary_sport_id
    player.position = (position or "").strip() or None
    player.gender = gender or None
    player.age_category = age_category or None
    player.biography = (biography or "").strip() or None
    player.contact_phone = (contact_phone or "").strip() or None
    player.contact_email = (contact_email or "").strip() or None
    player.is_public = is_public
    player.is_active = is_active
    db.session.flush()
    return player


def list_players(
    *,
    search: str = "",
    sport_id: int | None = None,
    active: str = "",
    page: int = 1,
    per_page: int = 20,
):
    stmt = select(Player).order_by(Player.display_name)
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Player.full_name.ilike(pattern),
                Player.display_name.ilike(pattern),
                Player.nickname.ilike(pattern),
            )
        )
    if sport_id:
        stmt = stmt.where(Player.primary_sport_id == sport_id)
    if active in {"1", "0"}:
        stmt = stmt.where(Player.is_active.is_(active == "1"))
    return db.paginate(stmt, page=page, per_page=per_page, error_out=False)


def toggle_player(player: Player) -> Player:
    player.is_active = not player.is_active
    return player


def player_choices(active_only: bool = True):
    stmt = select(Player).order_by(Player.display_name)
    if active_only:
        stmt = stmt.where(Player.is_active.is_(True))
    return [(player.id, player.display_name) for player in db.session.scalars(stmt).all()]
