from __future__ import annotations

from datetime import date

from app.extensions import db
from app.models import Location, Player, Role, Sport, Team, TeamMembership, User
from app.services.uploads import ImageValidationError, save_image
from app.utils.text import is_hex_color, is_valid_year, unique_slug
from sqlalchemy import or_, select
from sqlalchemy.orm import joinedload


def get_team(team_id: int) -> Team | None:
    return db.session.get(Team, team_id)


def _validate_team(
    *,
    name: str,
    sport_id: int,
    home_location_id: int | None,
    manager_id: int | None,
    color_primary: str | None,
    color_secondary: str | None,
    founded_year: int | None,
) -> None:
    if not name.strip():
        raise ValueError("Team name is required.")
    if db.session.get(Sport, sport_id) is None:
        raise ValueError("Select a valid sport.")
    if home_location_id and db.session.get(Location, home_location_id) is None:
        raise ValueError("The selected home location does not exist.")
    if color_primary and not is_hex_color(color_primary):
        raise ValueError("Primary color must be a six-digit hex value.")
    if color_secondary and not is_hex_color(color_secondary):
        raise ValueError("Secondary color must be a six-digit hex value.")
    if not is_valid_year(founded_year):
        raise ValueError("Founded year is outside the supported range.")
    if manager_id:
        manager = db.session.scalar(
            select(User)
            .join(User.roles)
            .where(User.id == manager_id, Role.name == "team_manager", User.is_active.is_(True))
        )
        if manager is None:
            raise ValueError("Select an active user with the team manager role.")


def create_team(
    *,
    name: str,
    sport_id: int,
    short_name: str | None = None,
    home_location_id: int | None = None,
    founded_year: int | None = None,
    manager_id: int | None = None,
    coach_name: str | None = None,
    color_primary: str | None = None,
    color_secondary: str | None = None,
    contact_phone: str | None = None,
    contact_email: str | None = None,
    description: str | None = None,
    logo=None,
    is_active: bool = True,
) -> Team:
    _validate_team(
        name=name,
        sport_id=sport_id,
        home_location_id=home_location_id,
        manager_id=manager_id,
        color_primary=color_primary,
        color_secondary=color_secondary,
        founded_year=founded_year,
    )
    try:
        logo_path = save_image(logo, "teams")
    except ImageValidationError as error:
        raise ValueError(str(error)) from error

    team = Team(
        name=name.strip(),
        short_name=(short_name or "").strip() or None,
        slug=unique_slug(Team, name, "team"),
        sport_id=sport_id,
        home_location_id=home_location_id,
        founded_year=founded_year,
        manager_id=manager_id,
        coach_name=(coach_name or "").strip() or None,
        color_primary=(color_primary or "").strip() or None,
        color_secondary=(color_secondary or "").strip() or None,
        contact_phone=(contact_phone or "").strip() or None,
        contact_email=(contact_email or "").strip() or None,
        description=(description or "").strip() or None,
        logo_path=logo_path,
        is_active=is_active,
    )
    db.session.add(team)
    db.session.flush()
    return team


def update_team(
    team: Team,
    *,
    name: str,
    sport_id: int,
    short_name: str | None = None,
    home_location_id: int | None = None,
    founded_year: int | None = None,
    manager_id: int | None = None,
    coach_name: str | None = None,
    color_primary: str | None = None,
    color_secondary: str | None = None,
    contact_phone: str | None = None,
    contact_email: str | None = None,
    description: str | None = None,
    logo=None,
    is_active: bool = True,
) -> Team:
    _validate_team(
        name=name,
        sport_id=sport_id,
        home_location_id=home_location_id,
        manager_id=manager_id,
        color_primary=color_primary,
        color_secondary=color_secondary,
        founded_year=founded_year,
    )
    if logo is not None and getattr(logo, "filename", ""):
        try:
            team.logo_path = save_image(logo, "teams")
        except ImageValidationError as error:
            raise ValueError(str(error)) from error

    team.name = name.strip()
    team.short_name = (short_name or "").strip() or None
    team.slug = unique_slug(Team, name, "team", exclude_id=team.id)
    team.sport_id = sport_id
    team.home_location_id = home_location_id
    team.founded_year = founded_year
    team.manager_id = manager_id
    team.coach_name = (coach_name or "").strip() or None
    team.color_primary = (color_primary or "").strip() or None
    team.color_secondary = (color_secondary or "").strip() or None
    team.contact_phone = (contact_phone or "").strip() or None
    team.contact_email = (contact_email or "").strip() or None
    team.description = (description or "").strip() or None
    team.is_active = is_active
    db.session.flush()
    return team


def list_teams(
    *,
    search: str = "",
    sport_id: int | None = None,
    active: str = "",
    page: int = 1,
    per_page: int = 20,
):
    stmt = (
        select(Team)
        .options(joinedload(Team.sport), joinedload(Team.home_location))
        .order_by(Team.name)
    )
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(or_(Team.name.ilike(pattern), Team.short_name.ilike(pattern)))
    if sport_id:
        stmt = stmt.where(Team.sport_id == sport_id)
    if active in {"1", "0"}:
        stmt = stmt.where(Team.is_active.is_(active == "1"))
    return db.paginate(stmt, page=page, per_page=per_page, error_out=False)


def toggle_team(team: Team) -> Team:
    team.is_active = not team.is_active
    return team


def team_roster(team: Team) -> list[TeamMembership]:
    stmt = (
        select(TeamMembership)
        .where(TeamMembership.team_id == team.id)
        .options(joinedload(TeamMembership.player))
        .order_by(TeamMembership.is_active.desc(), TeamMembership.jersey_number)
    )
    return list(db.session.scalars(stmt).all())


def _validate_jersey(jersey_number: int | None) -> None:
    if jersey_number is not None and not 0 <= jersey_number <= 99:
        raise ValueError("Jersey number must be between 0 and 99.")


def _unset_other_captains(team: Team, membership: TeamMembership | None = None) -> None:
    stmt = select(TeamMembership).where(
        TeamMembership.team_id == team.id,
        TeamMembership.is_active.is_(True),
        TeamMembership.is_captain.is_(True),
    )
    if membership is not None:
        stmt = stmt.where(TeamMembership.id != membership.id)
    for other in db.session.scalars(stmt).all():
        other.is_captain = False


def _unset_other_vice_captains(team: Team, membership: TeamMembership | None = None) -> None:
    stmt = select(TeamMembership).where(
        TeamMembership.team_id == team.id,
        TeamMembership.is_active.is_(True),
        TeamMembership.is_vice_captain.is_(True),
    )
    if membership is not None:
        stmt = stmt.where(TeamMembership.id != membership.id)
    for other in db.session.scalars(stmt).all():
        other.is_vice_captain = False


def add_member(
    team: Team,
    *,
    player_id: int,
    jersey_number: int | None = None,
    position: str | None = None,
    is_captain: bool = False,
    is_vice_captain: bool = False,
) -> TeamMembership:
    player = db.session.get(Player, player_id)
    if player is None or not player.is_active:
        raise ValueError("Select an active player.")
    _validate_jersey(jersey_number)

    membership = db.session.scalar(
        select(TeamMembership).where(
            TeamMembership.team_id == team.id,
            TeamMembership.player_id == player.id,
        )
    )
    if membership is not None and membership.is_active:
        raise ValueError("This player is already on the roster.")

    if is_captain:
        _unset_other_captains(team, membership)
    if is_vice_captain:
        _unset_other_vice_captains(team, membership)

    if membership is None:
        membership = TeamMembership(team_id=team.id, player_id=player.id)
        db.session.add(membership)
    else:
        membership.is_active = True
        membership.left_at = None
        membership.joined_at = date.today()

    membership.jersey_number = jersey_number
    membership.position = (position or "").strip() or None
    membership.is_captain = is_captain
    membership.is_vice_captain = is_vice_captain
    db.session.flush()
    return membership


def update_member(
    membership: TeamMembership,
    *,
    jersey_number: int | None,
    position: str | None,
    is_captain: bool,
    is_vice_captain: bool,
    is_active: bool,
) -> TeamMembership:
    _validate_jersey(jersey_number)
    if is_captain and is_active:
        _unset_other_captains(membership.team, membership)
    if is_vice_captain and is_active:
        _unset_other_vice_captains(membership.team, membership)

    membership.jersey_number = jersey_number
    membership.position = (position or "").strip() or None
    membership.is_captain = is_captain and is_active
    membership.is_vice_captain = is_vice_captain and is_active
    membership.is_active = is_active
    membership.left_at = None if is_active else date.today()
    db.session.flush()
    return membership


def remove_member(membership: TeamMembership) -> TeamMembership:
    membership.is_active = False
    membership.left_at = date.today()
    membership.is_captain = False
    membership.is_vice_captain = False
    db.session.flush()
    return membership


def manager_choices():
    stmt = (
        select(User)
        .join(User.roles)
        .where(Role.name == "team_manager", User.is_active.is_(True))
        .order_by(User.full_name)
    )
    return [(user.id, user.full_name) for user in db.session.scalars(stmt).unique().all()]
