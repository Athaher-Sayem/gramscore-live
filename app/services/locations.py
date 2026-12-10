from __future__ import annotations

from app.extensions import db
from app.models import Location
from app.models.location import PARENT_TYPE_MAP
from sqlalchemy import func, or_, select


def get_location(location_id: int) -> Location | None:
    return db.session.get(Location, location_id)


def validate_location_parent(location_type: str, parent: Location | None) -> None:
    if location_type not in PARENT_TYPE_MAP:
        raise ValueError("Choose a valid location type.")
    expected = PARENT_TYPE_MAP[location_type]
    if expected is None:
        if parent is not None:
            raise ValueError("A division cannot have a parent.")
        return
    if parent is None:
        raise ValueError(f"Select a {expected} as the parent.")
    if not parent.is_active:
        raise ValueError("The selected parent location is inactive.")
    if location_type in {"village", "locality"}:
        if parent.location_type not in {"union", "ward"}:
            raise ValueError("A village or locality must belong to a union or ward.")
    elif parent.location_type != expected:
        raise ValueError(f"A {location_type} must belong to a {expected}.")


def _check_duplicate(
    name: str,
    location_type: str,
    parent_id: int | None,
    exclude_id: int | None = None,
) -> None:
    stmt = select(Location).where(
        func.lower(Location.name) == name.strip().lower(),
        Location.location_type == location_type,
    )
    if parent_id is None:
        stmt = stmt.where(Location.parent_id.is_(None))
    else:
        stmt = stmt.where(Location.parent_id == parent_id)
    if exclude_id is not None:
        stmt = stmt.where(Location.id != exclude_id)
    if db.session.scalar(stmt) is not None:
        raise ValueError("A location with this name already exists here.")


def _is_descendant(candidate: Location, ancestor: Location) -> bool:
    node: Location | None = candidate
    while node is not None:
        if node.id == ancestor.id:
            return True
        node = node.parent
    return False


def create_location(
    *,
    name: str,
    name_bn: str | None,
    location_type: str,
    parent_id: int | None,
    code: str | None = None,
    is_active: bool = True,
) -> Location:
    name = name.strip()
    if not name:
        raise ValueError("Location name is required.")
    parent = db.session.get(Location, parent_id) if parent_id else None
    validate_location_parent(location_type, parent)
    _check_duplicate(name, location_type, parent.id if parent else None)

    location = Location(
        name=name,
        name_bn=(name_bn or "").strip() or None,
        location_type=location_type,
        parent_id=parent.id if parent else None,
        code=(code or "").strip() or None,
        is_active=is_active,
    )
    db.session.add(location)
    db.session.flush()
    return location


def update_location(
    location: Location,
    *,
    name: str,
    name_bn: str | None,
    location_type: str,
    parent_id: int | None,
    code: str | None = None,
    is_active: bool = True,
) -> Location:
    name = name.strip()
    if not name:
        raise ValueError("Location name is required.")
    parent = db.session.get(Location, parent_id) if parent_id else None
    validate_location_parent(location_type, parent)
    if parent is not None and (parent.id == location.id or _is_descendant(parent, location)):
        raise ValueError("A location cannot be its own parent or descendant.")
    _check_duplicate(
        name,
        location_type,
        parent.id if parent else None,
        exclude_id=location.id,
    )

    location.name = name
    location.name_bn = (name_bn or "").strip() or None
    location.location_type = location_type
    location.parent_id = parent.id if parent else None
    location.code = (code or "").strip() or None
    location.is_active = is_active
    db.session.flush()
    return location


def location_choices(active_only: bool = True):
    stmt = select(Location).order_by(Location.location_type, Location.name)
    if active_only:
        stmt = stmt.where(Location.is_active.is_(True))
    return [
        (location.id, f"{location.location_type.title()} — {location.full_name}")
        for location in db.session.scalars(stmt).all()
    ]


def list_locations(
    *,
    search: str = "",
    location_type: str = "",
    page: int = 1,
    per_page: int = 20,
):
    stmt = select(Location).order_by(Location.location_type, Location.name)
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(or_(Location.name.ilike(pattern), Location.name_bn.ilike(pattern)))
    if location_type:
        stmt = stmt.where(Location.location_type == location_type)
    return db.paginate(stmt, page=page, per_page=per_page, error_out=False)


def toggle_location(location: Location) -> Location:
    if location.is_active:
        active_children = [child for child in location.children if child.is_active]
        if active_children:
            raise ValueError("Deactivate child locations first.")
    location.is_active = not location.is_active
    return location
