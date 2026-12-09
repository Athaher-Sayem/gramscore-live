from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation

from app.extensions import db
from app.models import (
    Location,
    MatchSide,
    Pair,
    Player,
    Role,
    Ruleset,
    Sport,
    SportCategory,
    Team,
    Tournament,
    TournamentEntry,
    TournamentStaff,
    User,
    Venue,
)
from app.models.tournament import (
    ENTRY_STATUSES,
    STAFF_ROLES,
    TOURNAMENT_FORMATS,
    TOURNAMENT_STATUSES,
)
from app.services.uploads import ImageValidationError, save_image
from app.utils.text import unique_slug
from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

STATUS_TRANSITIONS = {
    "draft": {"registration_open", "upcoming", "cancelled"},
    "registration_open": {"registration_closed", "upcoming", "cancelled"},
    "registration_closed": {"upcoming", "ongoing", "cancelled"},
    "upcoming": {"ongoing", "cancelled"},
    "ongoing": {"completed", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}

DEFAULT_TIEBREAKS = {
    "football": ["points", "goal_difference", "goals_for", "name"],
    "cricket": ["points", "net_run_rate", "wins", "name"],
    "badminton": ["wins", "games_difference", "points_difference", "name"],
}


def get_tournament(tournament_id: int) -> Tournament | None:
    return db.session.get(Tournament, tournament_id)


def list_tournaments(
    *,
    search: str = "",
    sport_id: int | None = None,
    status: str = "",
    page: int = 1,
    per_page: int = 15,
):
    stmt = (
        select(Tournament)
        .options(selectinload(Tournament.sport), selectinload(Tournament.location))
        .order_by(Tournament.start_date.desc(), Tournament.name)
    )
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(or_(Tournament.name.ilike(pattern), Tournament.slug.ilike(pattern)))
    if sport_id:
        stmt = stmt.where(Tournament.sport_id == sport_id)
    if status:
        stmt = stmt.where(Tournament.status == status)
    return db.paginate(stmt, page=page, per_page=per_page, error_out=False)


def _validate_tournament(
    *,
    name: str,
    sport_id: int,
    category_id: int,
    location_id: int,
    venue_id: int | None,
    ruleset_id: int,
    start_date: date,
    end_date: date,
    registration_deadline: date | None,
    format: str,
    status: str,
    max_entries: int | None,
    registration_fee: Decimal | None,
) -> tuple[Sport, SportCategory, Ruleset]:
    if not name.strip():
        raise ValueError("Tournament name is required.")
    sport = db.session.get(Sport, sport_id)
    if sport is None:
        raise ValueError("Select a valid sport.")
    category = db.session.get(SportCategory, category_id)
    if category is None or category.sport_id != sport.id:
        raise ValueError("The selected category does not belong to the sport.")
    if db.session.get(Location, location_id) is None:
        raise ValueError("Select a valid location.")
    if venue_id and db.session.get(Venue, venue_id) is None:
        raise ValueError("Select a valid venue.")
    ruleset = db.session.get(Ruleset, ruleset_id)
    if ruleset is None or ruleset.sport_id != sport.id:
        raise ValueError("The selected ruleset does not belong to the sport.")
    if end_date < start_date:
        raise ValueError("The end date cannot be before the start date.")
    if registration_deadline and registration_deadline > start_date:
        raise ValueError("Registration must close on or before the start date.")
    if format not in TOURNAMENT_FORMATS:
        raise ValueError("Choose a valid tournament format.")
    if status not in TOURNAMENT_STATUSES:
        raise ValueError("Choose a valid tournament status.")
    if max_entries is not None and max_entries < 2:
        raise ValueError("Maximum entries must be at least 2.")
    if registration_fee is not None and registration_fee < 0:
        raise ValueError("Registration fee cannot be negative.")
    return sport, category, ruleset


def create_tournament(
    *,
    name: str,
    sport_id: int,
    category_id: int,
    organizer_id: int,
    location_id: int,
    venue_id: int | None,
    ruleset_id: int,
    start_date: date,
    end_date: date,
    registration_deadline: date | None = None,
    registration_fee: Decimal | None = None,
    prize_info: str | None = None,
    description: str | None = None,
    format: str = "round_robin",
    status: str = "draft",
    max_entries: int | None = None,
    image=None,
) -> Tournament:
    sport, category, _ = _validate_tournament(
        name=name,
        sport_id=sport_id,
        category_id=category_id,
        location_id=location_id,
        venue_id=venue_id,
        ruleset_id=ruleset_id,
        start_date=start_date,
        end_date=end_date,
        registration_deadline=registration_deadline,
        format=format,
        status=status,
        max_entries=max_entries,
        registration_fee=registration_fee,
    )
    try:
        image_path = save_image(image, "tournaments")
    except ImageValidationError as error:
        raise ValueError(str(error)) from error

    tournament = Tournament(
        name=name.strip(),
        slug=unique_slug(Tournament, name, "tournament"),
        description=(description or "").strip() or None,
        sport_id=sport.id,
        category_id=category.id,
        organizer_id=organizer_id,
        location_id=location_id,
        venue_id=venue_id,
        start_date=start_date,
        end_date=end_date,
        registration_deadline=registration_deadline,
        registration_fee=registration_fee,
        prize_info=(prize_info or "").strip() or None,
        image_path=image_path,
        ruleset_id=ruleset_id,
        status=status,
        format=format,
        max_entries=max_entries,
        tiebreak_config=DEFAULT_TIEBREAKS.get(sport.code, ["points", "name"]),
    )
    db.session.add(tournament)
    db.session.flush()
    db.session.add(
        TournamentStaff(tournament_id=tournament.id, user_id=organizer_id, role="organizer")
    )
    db.session.flush()
    return tournament


def update_tournament(
    tournament: Tournament,
    *,
    name: str,
    sport_id: int,
    category_id: int,
    location_id: int,
    venue_id: int | None,
    ruleset_id: int,
    start_date: date,
    end_date: date,
    registration_deadline: date | None = None,
    registration_fee: Decimal | None = None,
    prize_info: str | None = None,
    description: str | None = None,
    format: str = "round_robin",
    status: str = "draft",
    max_entries: int | None = None,
    image=None,
) -> Tournament:
    sport, category, _ = _validate_tournament(
        name=name,
        sport_id=sport_id,
        category_id=category_id,
        location_id=location_id,
        venue_id=venue_id,
        ruleset_id=ruleset_id,
        start_date=start_date,
        end_date=end_date,
        registration_deadline=registration_deadline,
        format=format,
        status=status,
        max_entries=max_entries,
        registration_fee=registration_fee,
    )
    if status != tournament.status and status not in STATUS_TRANSITIONS.get(
        tournament.status, set()
    ):
        raise ValueError(
            f"Cannot move a {tournament.status.replace('_', ' ')} tournament to "
            f"{status.replace('_', ' ')}."
        )
    if image is not None and getattr(image, "filename", ""):
        try:
            tournament.image_path = save_image(image, "tournaments")
        except ImageValidationError as error:
            raise ValueError(str(error)) from error

    tournament.name = name.strip()
    tournament.slug = unique_slug(Tournament, name, "tournament", exclude_id=tournament.id)
    tournament.description = (description or "").strip() or None
    tournament.sport_id = sport.id
    tournament.category_id = category.id
    tournament.location_id = location_id
    tournament.venue_id = venue_id
    tournament.start_date = start_date
    tournament.end_date = end_date
    tournament.registration_deadline = registration_deadline
    tournament.registration_fee = registration_fee
    tournament.prize_info = (prize_info or "").strip() or None
    tournament.ruleset_id = ruleset_id
    tournament.status = status
    tournament.format = format
    tournament.max_entries = max_entries
    tournament.tiebreak_config = DEFAULT_TIEBREAKS.get(sport.code, ["points", "name"])
    db.session.flush()
    return tournament


def change_status(tournament: Tournament, new_status: str) -> Tournament:
    if new_status not in TOURNAMENT_STATUSES:
        raise ValueError("Choose a valid tournament status.")
    if new_status not in STATUS_TRANSITIONS.get(tournament.status, set()):
        raise ValueError(
            f"Cannot move a {tournament.status.replace('_', ' ')} tournament to "
            f"{new_status.replace('_', ' ')}."
        )
    tournament.status = new_status
    db.session.flush()
    return tournament


def add_staff(tournament: Tournament, user_id: int, role: str) -> TournamentStaff:
    if role not in STAFF_ROLES:
        raise ValueError("Choose a valid staff role.")
    user = db.session.get(User, user_id)
    if user is None or not user.is_active:
        raise ValueError("Select an active user.")
    existing = db.session.scalar(
        select(TournamentStaff).where(
            TournamentStaff.tournament_id == tournament.id,
            TournamentStaff.user_id == user.id,
            TournamentStaff.role == role,
        )
    )
    if existing is not None:
        raise ValueError("This user already has that role in the tournament.")
    staff = TournamentStaff(tournament_id=tournament.id, user_id=user.id, role=role)
    db.session.add(staff)
    db.session.flush()
    return staff


def remove_staff(staff: TournamentStaff) -> None:
    if staff.role == "organizer":
        raise ValueError("The tournament organizer cannot be removed here.")
    db.session.delete(staff)
    db.session.flush()


def staff_user_choices():
    stmt = (
        select(User)
        .join(User.roles)
        .where(
            User.is_active.is_(True),
            Role.name.in_(("organizer", "manager", "scorer", "referee")),
        )
        .order_by(User.full_name)
    )
    return [(user.id, user.full_name) for user in db.session.scalars(stmt).unique().all()]


def _participant_for_entry(tournament: Tournament, entry_type: str, participant_id: int):
    if entry_type == "team":
        team = db.session.get(Team, participant_id)
        if team is None or not team.is_active:
            raise ValueError("Select an active team.")
        if team.sport_id != tournament.sport_id:
            raise ValueError("The team does not belong to this tournament's sport.")
        return team, team.name
    if entry_type == "player":
        player = db.session.get(Player, participant_id)
        if player is None or not player.is_active:
            raise ValueError("Select an active player.")
        if player.primary_sport_id and player.primary_sport_id != tournament.sport_id:
            raise ValueError("The player's primary sport does not match this tournament.")
        return player, player.display_name
    if entry_type == "pair":
        pair = db.session.get(Pair, participant_id)
        if pair is None or not pair.is_active:
            raise ValueError("Select an active pair.")
        for player in (pair.player_a, pair.player_b):
            if player.primary_sport_id and player.primary_sport_id != tournament.sport_id:
                raise ValueError("Both pair players must belong to this tournament's sport.")
        return pair, pair.name
    raise ValueError("Choose a valid entry type.")


def add_entry(
    tournament: Tournament,
    *,
    entry_type: str,
    participant_id: int,
    seed: int | None = None,
    status: str = "approved",
    registered_by_id: int | None = None,
    notes: str | None = None,
) -> TournamentEntry:
    if tournament.status not in {
        "draft",
        "registration_open",
        "registration_closed",
        "upcoming",
    }:
        raise ValueError("Entries cannot be added in the current tournament status.")
    if entry_type not in {"team", "player", "pair"}:
        raise ValueError("Choose a valid entry type.")
    expected_entry_type = (
        "player"
        if tournament.category.participant_type == "individual"
        else tournament.category.participant_type
    )
    if entry_type != expected_entry_type:
        raise ValueError("The entry type does not match the tournament category.")
    if status not in ENTRY_STATUSES:
        raise ValueError("Choose a valid entry status.")
    if tournament.max_entries:
        current = db.session.scalar(
            select(func.count(TournamentEntry.id)).where(
                TournamentEntry.tournament_id == tournament.id,
                TournamentEntry.status.notin_(("rejected", "withdrawn")),
            )
        )
        if (current or 0) >= tournament.max_entries:
            raise ValueError("The tournament has reached its entry limit.")

    participant, display_name = _participant_for_entry(tournament, entry_type, participant_id)
    existing = db.session.scalar(
        select(TournamentEntry).where(
            TournamentEntry.tournament_id == tournament.id,
            (
                (TournamentEntry.team_id == participant.id)
                if entry_type == "team"
                else (
                    (TournamentEntry.player_id == participant.id)
                    if entry_type == "player"
                    else (TournamentEntry.pair_id == participant.id)
                )
            ),
        )
    )
    if existing is not None:
        raise ValueError("This participant is already entered in the tournament.")

    entry = TournamentEntry(
        tournament_id=tournament.id,
        entry_type=entry_type,
        team_id=participant.id if entry_type == "team" else None,
        player_id=participant.id if entry_type == "player" else None,
        pair_id=participant.id if entry_type == "pair" else None,
        display_name=display_name,
        seed=seed,
        status=status,
        registered_by_id=registered_by_id,
        notes=(notes or "").strip() or None,
    )
    db.session.add(entry)
    db.session.flush()
    return entry


def update_entry_status(entry: TournamentEntry, status: str) -> TournamentEntry:
    if status not in ENTRY_STATUSES:
        raise ValueError("Choose a valid entry status.")
    if status == "approved" and entry.tournament.max_entries:
        approved = db.session.scalar(
            select(func.count(TournamentEntry.id)).where(
                TournamentEntry.tournament_id == entry.tournament_id,
                TournamentEntry.status == "approved",
                TournamentEntry.id != entry.id,
            )
        )
        if (approved or 0) >= entry.tournament.max_entries:
            raise ValueError("The tournament has reached its approved entry limit.")
    entry.status = status
    db.session.flush()
    return entry


def remove_entry(entry: TournamentEntry) -> TournamentEntry:
    used = db.session.scalar(select(MatchSide.id).where(MatchSide.entry_id == entry.id))
    if used is not None:
        raise ValueError("This entry is used in a fixture. Edit or cancel the fixture first.")
    entry.status = "withdrawn"
    db.session.flush()
    return entry


def list_entries(
    tournament: Tournament,
    *,
    status: str = "",
    page: int = 1,
    per_page: int = 20,
):
    stmt = (
        select(TournamentEntry)
        .where(TournamentEntry.tournament_id == tournament.id)
        .options(
            selectinload(TournamentEntry.team),
            selectinload(TournamentEntry.player),
            selectinload(TournamentEntry.pair),
        )
        .order_by(
            TournamentEntry.seed.is_(None),
            TournamentEntry.seed,
            TournamentEntry.display_name,
        )
    )
    if status:
        stmt = stmt.where(TournamentEntry.status == status)
    return db.paginate(stmt, page=page, per_page=per_page, error_out=False)


def entry_choices(tournament: Tournament, approved_only: bool = True):
    stmt = select(TournamentEntry).where(TournamentEntry.tournament_id == tournament.id)
    if approved_only:
        stmt = stmt.where(TournamentEntry.status == "approved")
    stmt = stmt.order_by(
        TournamentEntry.seed.is_(None), TournamentEntry.seed, TournamentEntry.display_name
    )
    return [(entry.id, entry.display_name) for entry in db.session.scalars(stmt).all()]


def participant_choices(entry_type: str):
    if entry_type == "team":
        stmt = select(Team).where(Team.is_active.is_(True)).order_by(Team.name)
        return [(team.id, team.name) for team in db.session.scalars(stmt).all()]
    if entry_type == "player":
        stmt = select(Player).where(Player.is_active.is_(True)).order_by(Player.display_name)
        return [(player.id, player.display_name) for player in db.session.scalars(stmt).all()]
    if entry_type == "pair":
        stmt = select(Pair).where(Pair.is_active.is_(True)).order_by(Pair.name)
        return [(pair.id, pair.name) for pair in db.session.scalars(stmt).all()]
    return []


def parse_decimal(value) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError) as error:
        raise ValueError("Enter a valid amount.") from error
