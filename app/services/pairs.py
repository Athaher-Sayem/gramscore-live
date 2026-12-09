from __future__ import annotations

from app.extensions import db
from app.models import Pair, Player
from app.models.pair import PAIR_STATUSES
from sqlalchemy import select


def get_pair(pair_id: int) -> Pair | None:
    return db.session.get(Pair, pair_id)


def _validate_players(player_a_id: int, player_b_id: int) -> tuple[Player, Player]:
    player_a = db.session.get(Player, player_a_id)
    player_b = db.session.get(Player, player_b_id)
    if player_a is None or player_b is None:
        raise ValueError("Select two valid players.")
    if player_a.id == player_b.id:
        raise ValueError("A pair must contain two different players.")
    if not player_a.is_active or not player_b.is_active:
        raise ValueError("Both players must be active.")
    return player_a, player_b


def _validate_status(status: str) -> None:
    if status not in PAIR_STATUSES:
        raise ValueError("Choose a valid pair status.")


def create_pair(
    *,
    name: str,
    player_a_id: int,
    player_b_id: int,
    status: str = "active",
    is_active: bool = True,
) -> Pair:
    player_a, player_b = _validate_players(player_a_id, player_b_id)
    _validate_status(status)
    pair = Pair(
        name=(name or "").strip() or f"{player_a.display_name} / {player_b.display_name}",
        player_a_id=player_a.id,
        player_b_id=player_b.id,
        status=status,
        is_active=is_active,
    )
    db.session.add(pair)
    db.session.flush()
    return pair


def update_pair(
    pair: Pair,
    *,
    name: str,
    player_a_id: int,
    player_b_id: int,
    status: str,
    is_active: bool = True,
) -> Pair:
    player_a, player_b = _validate_players(player_a_id, player_b_id)
    _validate_status(status)
    pair.name = (name or "").strip() or f"{player_a.display_name} / {player_b.display_name}"
    pair.player_a_id = player_a.id
    pair.player_b_id = player_b.id
    pair.status = status
    pair.is_active = is_active
    db.session.flush()
    return pair


def list_pairs(
    *,
    search: str = "",
    status: str = "",
    page: int = 1,
    per_page: int = 20,
):
    stmt = select(Pair).order_by(Pair.name)
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(Pair.name.ilike(pattern))
    if status:
        stmt = stmt.where(Pair.status == status)
    return db.paginate(stmt, page=page, per_page=per_page, error_out=False)


def toggle_pair(pair: Pair) -> Pair:
    pair.is_active = not pair.is_active
    pair.status = "active" if pair.is_active else "inactive"
    return pair
