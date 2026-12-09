from __future__ import annotations

from app.extensions import db
from app.models import Location, Sport, Venue
from app.models.venue import VENUE_TYPES
from app.services.uploads import ImageValidationError, save_image
from app.utils.text import unique_slug
from sqlalchemy import or_, select
from sqlalchemy.orm import joinedload, selectinload

FACILITY_KEYS = ("football_fields", "cricket_grounds", "badminton_courts")


def get_venue(venue_id: int) -> Venue | None:
    return db.session.get(Venue, venue_id)


def _sports_for_ids(sport_ids: list[int]) -> list[Sport]:
    if not sport_ids:
        raise ValueError("Select at least one sport for the venue.")
    sports = list(db.session.scalars(select(Sport).where(Sport.id.in_(sport_ids))).all())
    if len(sports) != len(set(sport_ids)):
        raise ValueError("One or more selected sports do not exist.")
    return sports


def build_facilities(
    football_fields: int = 0,
    cricket_grounds: int = 0,
    badminton_courts: int = 0,
) -> dict:
    values = {
        "football_fields": football_fields,
        "cricket_grounds": cricket_grounds,
        "badminton_courts": badminton_courts,
    }
    for key, value in values.items():
        if value < 0 or value > 50:
            raise ValueError(f"{key.replace('_', ' ').title()} must be between 0 and 50.")
    return {key: value for key, value in values.items() if value}


def _validate_venue(
    *,
    name: str,
    venue_type: str,
    location_id: int,
) -> Location:
    name = name.strip()
    if not name:
        raise ValueError("Venue name is required.")
    if venue_type not in VENUE_TYPES:
        raise ValueError("Choose a valid venue type.")
    location = db.session.get(Location, location_id)
    if location is None or not location.is_active:
        raise ValueError("Select an active location.")
    return location


def create_venue(
    *,
    name: str,
    venue_type: str,
    location_id: int,
    sport_ids: list[int],
    address: str | None = None,
    description: str | None = None,
    facilities: dict | None = None,
    photo=None,
    is_active: bool = True,
) -> Venue:
    _validate_venue(name=name, venue_type=venue_type, location_id=location_id)
    sports = _sports_for_ids(sport_ids)
    try:
        photo_path = save_image(photo, "venues")
    except ImageValidationError as error:
        raise ValueError(str(error)) from error

    venue = Venue(
        name=name.strip(),
        slug=unique_slug(Venue, name, "venue"),
        venue_type=venue_type,
        location_id=location_id,
        address=(address or "").strip() or None,
        description=(description or "").strip() or None,
        facilities=facilities or {},
        photo_path=photo_path,
        is_active=is_active,
    )
    venue.sports = sports
    db.session.add(venue)
    db.session.flush()
    return venue


def update_venue(
    venue: Venue,
    *,
    name: str,
    venue_type: str,
    location_id: int,
    sport_ids: list[int],
    address: str | None = None,
    description: str | None = None,
    facilities: dict | None = None,
    photo=None,
    is_active: bool = True,
) -> Venue:
    _validate_venue(name=name, venue_type=venue_type, location_id=location_id)
    sports = _sports_for_ids(sport_ids)
    if photo is not None and getattr(photo, "filename", ""):
        try:
            venue.photo_path = save_image(photo, "venues")
        except ImageValidationError as error:
            raise ValueError(str(error)) from error

    venue.name = name.strip()
    venue.slug = unique_slug(Venue, name, "venue", exclude_id=venue.id)
    venue.venue_type = venue_type
    venue.location_id = location_id
    venue.address = (address or "").strip() or None
    venue.description = (description or "").strip() or None
    venue.facilities = facilities or {}
    venue.is_active = is_active
    venue.sports = sports
    db.session.flush()
    return venue


def venue_choices():
    stmt = select(Venue).where(Venue.is_active.is_(True)).order_by(Venue.name)
    return [(venue.id, venue.name) for venue in db.session.scalars(stmt).all()]


def list_venues(
    *,
    search: str = "",
    sport_id: int | None = None,
    location_id: int | None = None,
    page: int = 1,
    per_page: int = 20,
):
    stmt = (
        select(Venue)
        .options(selectinload(Venue.sports), joinedload(Venue.location))
        .order_by(Venue.name)
    )
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(or_(Venue.name.ilike(pattern), Venue.address.ilike(pattern)))
    if sport_id:
        stmt = stmt.join(Venue.sports).where(Sport.id == sport_id)
    if location_id:
        stmt = stmt.where(Venue.location_id == location_id)
    return db.paginate(stmt, page=page, per_page=per_page, error_out=False)


def toggle_venue(venue: Venue) -> Venue:
    venue.is_active = not venue.is_active
    return venue
