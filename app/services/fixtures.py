from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.extensions import db
from app.models import (
    Match,
    MatchOfficial,
    MatchSide,
    Role,
    Sport,
    Tournament,
    TournamentEntry,
    User,
    Venue,
)
from app.models.match import MATCH_STATUSES
from app.services.progression import update_later_rounds
from app.utils.text import unique_slug
from flask import current_app
from sqlalchemy import or_, select
from sqlalchemy.orm import selectinload

SLOTS_PER_DAY = 6
SLOT_TIMES = (time(9, 0), time(10, 30), time(12, 0), time(14, 0), time(15, 30), time(17, 0))


@dataclass(frozen=True)
class SourceRef:
    match: Match
    side: str | None
    label: str


@dataclass(frozen=True)
class Placeholder:
    label: str


def get_match(match_id: int) -> Match | None:
    return db.session.get(Match, match_id)


def _tz() -> ZoneInfo:
    return ZoneInfo(current_app.config["APP_TIMEZONE"])


def _aware(value: datetime | date) -> datetime:
    result = value if isinstance(value, datetime) else datetime.combine(value, time(9, 0))
    if result.tzinfo is None:
        return result.replace(tzinfo=_tz())
    return result


def _participant_label(participant) -> str:
    if isinstance(participant, TournamentEntry):
        return participant.display_name
    if isinstance(participant, SourceRef):
        return participant.label
    if isinstance(participant, Placeholder):
        return participant.label
    raise TypeError("Unsupported match participant.")


def _official_role(sport: Sport) -> str:
    return "umpire" if sport.code == "cricket" else "referee"


def _schedule_slots(tournament: Tournament, count: int) -> list[datetime]:
    available_days = (tournament.end_date - tournament.start_date).days + 1
    required_days = math.ceil(count / SLOTS_PER_DAY)
    if required_days > available_days:
        raise ValueError(
            "The tournament dates do not have enough slots for these fixtures. "
            "Extend the dates or create fixtures manually."
        )
    slots = []
    for index in range(count):
        day_offset, slot_index = divmod(index, SLOTS_PER_DAY)
        day = tournament.start_date + timedelta(days=day_offset)
        slots.append(datetime.combine(day, SLOT_TIMES[slot_index], tzinfo=_tz()))
    return slots


def _round_name(match_count: int, round_number: int) -> str:
    if match_count == 1:
        return "Final"
    if match_count == 2:
        return "Semi-final"
    if match_count == 4:
        return "Quarter-final"
    return f"Round {round_number}"


def _create_match(
    tournament: Tournament,
    *,
    side_a,
    side_b,
    scheduled_at: datetime,
    round_name: str | None,
    group_name: str | None,
    stage: str | None,
    bracket_position: int | None,
    created_by_id: int | None,
    status: str = "scheduled",
    venue_id: int | None = None,
    scorer_id: int | None = None,
    official_id: int | None = None,
) -> Match:
    label_a = _participant_label(side_a)
    label_b = _participant_label(side_b)
    slug_base = f"{tournament.name} {label_a} vs {label_b} {round_name or ''}"[:180]
    match = Match(
        slug=unique_slug(Match, slug_base, "match"),
        tournament_id=tournament.id,
        sport_id=tournament.sport_id,
        category_id=tournament.category_id,
        venue_id=venue_id if venue_id is not None else tournament.venue_id,
        scheduled_at=_aware(scheduled_at),
        status=status,
        round_name=round_name,
        group_name=group_name,
        stage=stage,
        bracket_position=bracket_position,
        ruleset_id=tournament.ruleset_id,
        ruleset_snapshot=dict(tournament.ruleset.config),
        scorer_id=scorer_id,
        created_by_id=created_by_id,
    )
    db.session.add(match)
    db.session.flush()

    for label, participant, is_home in (("A", side_a, True), ("B", side_b, False)):
        if isinstance(participant, TournamentEntry):
            side = MatchSide(
                match_id=match.id,
                side=label,
                entry_id=participant.id,
                display_name_snapshot=participant.display_name,
                is_home=is_home,
            )
        elif isinstance(participant, SourceRef):
            side = MatchSide(
                match_id=match.id,
                side=label,
                source_match_id=participant.match.id,
                source_side=participant.side,
                display_name_snapshot=participant.label,
                is_home=is_home,
            )
        elif isinstance(participant, Placeholder):
            side = MatchSide(
                match_id=match.id,
                side=label,
                display_name_snapshot=participant.label,
                is_home=is_home,
            )
        else:
            raise TypeError("Unsupported match participant.")
        db.session.add(side)

    if official_id:
        db.session.add(
            MatchOfficial(
                match_id=match.id,
                user_id=official_id,
                role=_official_role(tournament.sport),
            )
        )
    db.session.flush()
    return match


def _round_robin_pairs(items: list):
    if len(items) % 2:
        items = [*items, None]
    rotation = list(items)
    rounds = []
    for _ in range(len(rotation) - 1):
        pairs = []
        for index in range(len(rotation) // 2):
            first = rotation[index]
            second = rotation[-1 - index]
            if first is not None and second is not None:
                pairs.append((first, second))
        rounds.append(pairs)
        rotation = [rotation[0], rotation[-1], *rotation[1:-1]]
    return rounds


def _generate_round_robin(
    tournament: Tournament,
    entries: list[TournamentEntry],
    created_by_id: int | None,
    group_name: str | None = None,
) -> list[Match]:
    rounds = _round_robin_pairs(entries)
    matches: list[Match] = []
    slots = _schedule_slots(tournament, sum(len(round_pairs) for round_pairs in rounds))
    slot_index = 0
    for round_number, round_pairs in enumerate(rounds, start=1):
        for side_a, side_b in round_pairs:
            match = _create_match(
                tournament,
                side_a=side_a,
                side_b=side_b,
                scheduled_at=slots[slot_index],
                round_name=f"Round {round_number}",
                group_name=group_name,
                stage="group" if group_name else "league",
                bracket_position=len(matches) + 1,
                created_by_id=created_by_id,
            )
            matches.append(match)
            slot_index += 1
    return matches


def _generate_knockout(
    tournament: Tournament,
    entries: list[TournamentEntry],
    created_by_id: int | None,
) -> list[Match]:
    participants: list = list(entries)
    matches: list[Match] = []
    round_number = 1
    while len(participants) > 1:
        next_participants: list = []
        pair_count = math.ceil(len(participants) / 2)
        round_name = _round_name(pair_count, round_number)
        for index in range(0, len(participants), 2):
            first = participants[index]
            second = participants[index + 1] if index + 1 < len(participants) else None
            if first is None and second is None:
                continue
            if second is None:
                next_participants.append(first)
                continue
            if first is None:
                next_participants.append(second)
                continue
            match = _create_match(
                tournament,
                side_a=first,
                side_b=second,
                scheduled_at=tournament.start_date,
                round_name=round_name,
                group_name=None,
                stage="knockout",
                bracket_position=len(matches) + 1,
                created_by_id=created_by_id,
            )
            matches.append(match)
            next_participants.append(
                SourceRef(
                    match,
                    None,
                    f"Winner of {round_name} match {len(matches)}",
                )
            )
        participants = next_participants
        round_number += 1

    slots = _schedule_slots(tournament, len(matches))
    for match, slot in zip(matches, slots, strict=True):
        match.scheduled_at = slot
    db.session.flush()
    return matches


def _generate_group_stage(
    tournament: Tournament,
    entries: list[TournamentEntry],
    created_by_id: int | None,
) -> list[Match]:
    group_a = entries[0::2]
    group_b = entries[1::2]
    if len(group_a) < 2 or len(group_b) < 2:
        raise ValueError("Group stage needs at least two entries in each group.")
    matches = _generate_round_robin(tournament, group_a, created_by_id, group_name="Group A")
    matches.extend(_generate_round_robin(tournament, group_b, created_by_id, group_name="Group B"))

    semi_one = _create_match(
        tournament,
        side_a=Placeholder("Group A winner"),
        side_b=Placeholder("Group B runner-up"),
        scheduled_at=tournament.end_date,
        round_name="Semi-final",
        group_name=None,
        stage="knockout",
        bracket_position=len(matches) + 1,
        created_by_id=created_by_id,
    )
    semi_two = _create_match(
        tournament,
        side_a=Placeholder("Group B winner"),
        side_b=Placeholder("Group A runner-up"),
        scheduled_at=tournament.end_date,
        round_name="Semi-final",
        group_name=None,
        stage="knockout",
        bracket_position=len(matches) + 2,
        created_by_id=created_by_id,
    )
    final = _create_match(
        tournament,
        side_a=SourceRef(semi_one, None, "Winner of semi-final 1"),
        side_b=SourceRef(semi_two, None, "Winner of semi-final 2"),
        scheduled_at=tournament.end_date,
        round_name="Final",
        group_name=None,
        stage="knockout",
        bracket_position=len(matches) + 3,
        created_by_id=created_by_id,
    )
    matches.extend([semi_one, semi_two, final])

    slots = _schedule_slots(tournament, len(matches))
    for match, slot in zip(matches, slots, strict=True):
        match.scheduled_at = slot
    db.session.flush()
    return matches


def generate_fixtures(tournament: Tournament, created_by_id: int | None) -> list[Match]:
    existing = db.session.scalar(select(Match.id).where(Match.tournament_id == tournament.id))
    if existing is not None:
        raise ValueError("Fixtures already exist for this tournament.")
    entries = tournament.approved_entries
    if len(entries) < 2:
        raise ValueError("Approve at least two entries before generating fixtures.")
    entries.sort(key=lambda entry: (entry.seed is None, entry.seed or 0, entry.display_name))
    if tournament.format == "knockout":
        return _generate_knockout(tournament, entries, created_by_id)
    if tournament.format == "group_knockout":
        return _generate_group_stage(tournament, entries, created_by_id)
    return _generate_round_robin(tournament, entries, created_by_id)


def _entry_for_tournament(tournament: Tournament, entry_id: int) -> TournamentEntry:
    entry = db.session.get(TournamentEntry, entry_id)
    if entry is None or entry.tournament_id != tournament.id:
        raise ValueError("Select an entry from this tournament.")
    if entry.status != "approved":
        raise ValueError("Only approved entries can be placed in a fixture.")
    return entry


def create_manual_match(
    tournament: Tournament,
    *,
    side_a_entry_id: int,
    side_b_entry_id: int,
    scheduled_at: datetime,
    created_by_id: int | None,
    venue_id: int | None = None,
    scorer_id: int | None = None,
    official_id: int | None = None,
    round_name: str | None = None,
    group_name: str | None = None,
    stage: str | None = None,
    status: str = "scheduled",
) -> Match:
    if side_a_entry_id == side_b_entry_id:
        raise ValueError("A fixture needs two different entries.")
    side_a = _entry_for_tournament(tournament, side_a_entry_id)
    side_b = _entry_for_tournament(tournament, side_b_entry_id)
    if status not in MATCH_STATUSES:
        raise ValueError("Choose a valid match status.")
    if venue_id and db.session.get(Venue, venue_id) is None:
        raise ValueError("Select a valid venue.")
    return _create_match(
        tournament,
        side_a=side_a,
        side_b=side_b,
        scheduled_at=scheduled_at,
        round_name=round_name,
        group_name=group_name,
        stage=stage,
        bracket_position=None,
        created_by_id=created_by_id,
        status=status,
        venue_id=venue_id,
        scorer_id=scorer_id,
        official_id=official_id,
    )


def update_match(
    match: Match,
    *,
    scheduled_at: datetime,
    status: str,
    side_a_entry_id: int | None = None,
    side_b_entry_id: int | None = None,
    side_a_label: str | None = None,
    side_b_label: str | None = None,
    venue_id: int | None = None,
    scorer_id: int | None = None,
    official_id: int | None = None,
    round_name: str | None = None,
    group_name: str | None = None,
    stage: str | None = None,
    winner_side: str | None = None,
    result_summary: str | None = None,
) -> Match:
    if status not in MATCH_STATUSES:
        raise ValueError("Choose a valid match status.")
    if side_a_entry_id and side_b_entry_id and side_a_entry_id == side_b_entry_id:
        raise ValueError("A fixture needs two different entries.")
    if venue_id and db.session.get(Venue, venue_id) is None:
        raise ValueError("Select a valid venue.")
    if winner_side not in (None, "A", "B"):
        raise ValueError("Choose a valid winner.")

    match.scheduled_at = _aware(scheduled_at)
    match.status = status
    match.venue_id = venue_id
    match.scorer_id = scorer_id
    match.round_name = (round_name or "").strip() or None
    match.group_name = (group_name or "").strip() or None
    match.stage = (stage or "").strip() or None
    match.winner_side = winner_side
    match.result_summary = (result_summary or "").strip() or None

    if match.tournament:
        for label, entry_id, text_label in (
            ("A", side_a_entry_id, side_a_label),
            ("B", side_b_entry_id, side_b_label),
        ):
            side = match.side(label)
            if side is None:
                continue
            if entry_id:
                entry = _entry_for_tournament(match.tournament, entry_id)
                side.entry_id = entry.id
                side.source_match_id = None
                side.source_side = None
                side.display_name_snapshot = entry.display_name
            elif text_label:
                side.display_name_snapshot = text_label.strip()

    if official_id:
        match.officials.clear()
        db.session.add(
            MatchOfficial(
                match_id=match.id,
                user_id=official_id,
                role=_official_role(match.sport),
            )
        )
    db.session.flush()
    update_later_rounds(match)
    return match


def list_matches(
    *,
    search: str = "",
    tournament_id: int | None = None,
    sport_id: int | None = None,
    status: str = "",
    page: int = 1,
    per_page: int = 20,
):
    stmt = (
        select(Match)
        .options(
            selectinload(Match.sides),
            selectinload(Match.tournament),
            selectinload(Match.sport),
            selectinload(Match.venue),
        )
        .order_by(Match.scheduled_at)
    )
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(or_(Match.slug.ilike(pattern), Match.round_name.ilike(pattern)))
    if tournament_id:
        stmt = stmt.where(Match.tournament_id == tournament_id)
    if sport_id:
        stmt = stmt.where(Match.sport_id == sport_id)
    if status:
        stmt = stmt.where(Match.status == status)
    return db.paginate(stmt, page=page, per_page=per_page, error_out=False)


def scorer_choices():
    stmt = (
        select(User)
        .join(User.roles)
        .where(User.is_active.is_(True), Role.name == "scorer")
        .order_by(User.full_name)
    )
    return [(user.id, user.full_name) for user in db.session.scalars(stmt).unique().all()]


def official_choices(sport_code: str):
    role = "referee" if sport_code != "cricket" else "umpire"
    stmt = (
        select(User)
        .join(User.roles)
        .where(User.is_active.is_(True), Role.name == role)
        .order_by(User.full_name)
    )
    return [(user.id, user.full_name) for user in db.session.scalars(stmt).unique().all()]


def match_snapshot(match: Match) -> dict:
    return {
        "id": match.id,
        "slug": match.slug,
        "status": match.status,
        "scheduled_at": match.scheduled_at.isoformat() if match.scheduled_at else None,
        "tournament_id": match.tournament_id,
        "sides": [
            {
                "side": side.side,
                "entry_id": side.entry_id,
                "display_name": side.display_name_snapshot,
            }
            for side in match.sides
        ],
    }
