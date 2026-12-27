"""Demo tournaments for a first look and for public demos.

Every match is played through the same scoring services the scorers use, so the demo
shows real behavior. All teams and people are invented.
"""

from __future__ import annotations

import random
import secrets
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.extensions import db
from app.models import Location, Match, Sport, SportCategory, Tournament, User
from app.services import badminton_scoring, cricket_scoring, football_scoring
from app.services.cricket_common import replay_innings
from app.services.fixtures import generate_fixtures
from app.services.locations import create_location
from app.services.pairs import create_pair
from app.services.players import create_player
from app.services.scoring.rules import (
    BadmintonRules,
    CricketRules,
    FootballRules,
    create_ruleset,
    seed_rulesets,
)
from app.services.sports import seed_sports
from app.services.teams import add_member, create_team
from app.services.tournaments import add_entry, create_tournament
from app.services.users import create_user, ensure_roles
from app.utils.i18n import get_timezone
from sqlalchemy import select

DEMO_USER = "demo_scorer"
# fmt: off
FIRST = (
    "Arif", "Rakib", "Sumon", "Tanvir", "Nayeem", "Shuvo", "Imran", "Jahid", "Mamun", "Rasel",
    "Sabbir", "Hasan", "Fahim", "Rony", "Masud", "Kawsar", "Selim", "Bappi", "Liton", "Polash",
)
LAST = (
    "Hossain", "Islam", "Ahmed", "Rahman", "Khan", "Mia", "Sarker", "Das", "Uddin", "Sheikh",
)
# fmt: on


class _Demo:
    def __init__(self, actor: User, location: Location):
        self.actor = actor
        self.location = location
        self.random = random.Random(7)
        self.names = [f"{first} {last}" for last in LAST for first in FIRST]
        self.random.shuffle(self.names)

    def player(self, sport: Sport):
        player = create_player(full_name=self.names.pop(), primary_sport_id=sport.id)
        db.session.flush()
        return player

    def tournament(self, code: str, category: str, name: str, rules, format: str, prize: str):
        sport = db.session.scalar(select(Sport).where(Sport.code == code))
        category_row = db.session.scalar(
            select(SportCategory).where(
                SportCategory.sport_id == sport.id, SportCategory.name == category
            )
        )
        ruleset = create_ruleset(
            sport_id=sport.id, name=f"{name} rules", version=1, config=rules.model_dump()
        )
        db.session.flush()
        today = datetime.now(get_timezone()).date()
        tournament = create_tournament(
            name=name,
            sport_id=sport.id,
            category_id=category_row.id,
            organizer_id=self.actor.id,
            location_id=self.location.id,
            venue_id=None,
            ruleset_id=ruleset.id,
            start_date=today,
            end_date=today + timedelta(days=2),
            description="Demo tournament. The teams and players are invented.",
            prize_info=prize,
            format=format,
            status="registration_open",
        )
        return sport, tournament

    def teams(self, sport: Sport, tournament: Tournament, names: list[str], size: int) -> None:
        for seed, name in enumerate(names, start=1):
            team = create_team(name=name, sport_id=sport.id, home_location_id=self.location.id)
            db.session.flush()
            for number in range(1, size + 1):
                add_member(team, player_id=self.player(sport).id, jersey_number=number)
            db.session.flush()
            add_entry(tournament, entry_type="team", participant_id=team.id, seed=seed)
        db.session.flush()

    def fixtures(self, tournament: Tournament) -> list[Match]:
        db.session.expire(tournament, ["entries"])
        matches = generate_fixtures(tournament, self.actor.id)
        now = datetime.now(UTC)
        for index, match in enumerate(matches):
            match.scheduled_at = now + timedelta(minutes=45 * (index + 1))
            match.scorer_id = self.actor.id
        tournament.status = "ongoing"
        db.session.commit()
        return matches

    def _players(self, match: Match, side: str) -> list[int]:
        return [
            member.player_id
            for member in sorted(
                match.side(side).entry.team.memberships, key=lambda item: item.jersey_number
            )
        ]

    def _start_now(self, match: Match) -> None:
        match.scheduled_at = datetime.now(UTC) - timedelta(minutes=30)

    # Football

    def football(self, match: Match, goals: list[tuple[int, str]], finish: bool) -> None:
        squads = {side: self._players(match, side) for side in "AB"}
        for side, squad in squads.items():
            football_scoring.save_lineups(
                match,
                side=side,
                starters=squad[:5],
                substitutes=squad[5:],
                captain_id=squad[2],
                goalkeeper_id=squad[0],
            )
        db.session.flush()
        self._start_now(match)
        self._football_event(match, "match_start", {})
        clock = 0
        for minute, side in goals:
            self._pass_minutes(match, minute - clock)
            clock = minute
            scorer, helper = self.random.sample(squads[side][1:5], 2)
            self._football_event(
                match, "goal", {"side": side, "player_id": scorer, "related_player_id": helper}
            )
        self._pass_minutes(match, 2)
        if finish:
            self._football_event(match, "full_time", {})

    def _pass_minutes(self, match: Match, minutes: int) -> None:
        """Pretend time went by, so that demo goals fall in believable minutes."""
        state = match.football_state
        state.clock_started_at -= timedelta(minutes=minutes)
        match.started_at -= timedelta(minutes=minutes)
        db.session.flush()

    def _football_event(self, match: Match, event_type: str, payload: dict) -> None:
        football_scoring.record_event(
            match.id,
            actor=self.actor,
            event_type=event_type,
            payload=payload,
            client_uuid=str(uuid4()),
            expected_version=match.version,
        )

    # Cricket

    def cricket(self, match: Match, balls_in_second: int | None) -> None:
        """Play a match, or stop after some balls of the second innings to leave it live."""
        self._start_now(match)
        squads = {side: self._players(match, side) for side in "AB"}
        cricket_scoring.setup_match(
            match,
            side_a_players=squads["A"],
            side_b_players=squads["B"],
            toss_winner_side="A",
            toss_decision="bat",
            opening_striker_id=squads["A"][0],
            opening_non_striker_id=squads["A"][1],
            opening_bowler_id=squads["B"][-1],
        )
        db.session.commit()
        self._innings(match, squads["A"], squads["B"], None)
        cricket_scoring.setup_second_innings(
            match,
            opening_striker_id=squads["B"][0],
            opening_non_striker_id=squads["B"][1],
            opening_bowler_id=squads["A"][-1],
        )
        db.session.commit()
        self._innings(match, squads["B"], squads["A"], balls_in_second)

    def _innings(self, match, batting: list[int], bowling: list[int], limit: int | None) -> None:
        innings = match.cricket_state.current_innings
        next_batter = 2
        played = 0
        while innings.status == "in_progress" and (limit is None or played < limit):
            state = replay_innings(innings)
            payload = {"runs_batter": self.random.choice((0, 0, 1, 1, 1, 2, 4, 6))}
            if state.get("bowler_id") is None:
                over = state["legal_balls"] // innings.balls_per_over
                payload["new_bowler_id"] = bowling[-1 - over % 5]
            chance = self.random.random()
            if chance < 0.06:
                payload.update(runs_batter=0, extras_type="wide", extras_runs=1)
            elif chance < 0.16 and next_batter < len(batting):
                payload.update(
                    runs_batter=0,
                    is_wicket=True,
                    wicket_type="caught",
                    dismissed_player_id=state["striker_id"],
                    fielder_id=self.random.choice(bowling[:3]),
                    new_batter_id=batting[next_batter],
                )
                next_batter += 1
            cricket_scoring.record_delivery(
                match.id,
                actor=self.actor,
                payload=payload,
                client_uuid=str(uuid4()),
                expected_version=match.version,
            )
            played += 1

    # Badminton

    def badminton(self, match: Match, rallies: int | None) -> None:
        self._start_now(match)
        players = {
            side: [player.id for player in badminton_scoring.side_players(match, side)]
            for side in "AB"
        }
        badminton_scoring.setup_match(
            match,
            first_server_side="A",
            first_server_player_id=players["A"][0],
            first_receiver_player_id=players["B"][0],
        )
        db.session.commit()
        played = 0
        while match.status != "completed" and (rallies is None or played < rallies):
            if match.badminton_state.status == "game_break":
                badminton_scoring.start_next_game(
                    match.id,
                    actor=self.actor,
                    client_uuid=str(uuid4()),
                    expected_version=match.version,
                )
                continue
            badminton_scoring.record_rally(
                match.id,
                actor=self.actor,
                scoring_side="A" if self.random.random() < 0.55 else "B",
                client_uuid=str(uuid4()),
                expected_version=match.version,
            )
            played += 1


def seed_demo(password: str | None = None) -> None:
    if db.session.scalar(select(User.id).where(User.username == DEMO_USER)):
        raise ValueError("The demo tournaments already exist.")
    ensure_roles()
    seed_sports()
    seed_rulesets()
    db.session.flush()
    actor = create_user(
        username=DEMO_USER,
        email="demo_scorer@example.com",
        full_name="Demo Scorer",
        password=password or secrets.token_urlsafe(32),
        role_names=("scorer",),
    )
    location = db.session.scalar(select(Location).where(Location.name == "Demo Division"))
    if location is None:
        location = create_location(
            name="Demo Division",
            name_bn="ডেমো বিভাগ",
            location_type="division",
            parent_id=None,
        )
    db.session.flush()
    demo = _Demo(actor, location)

    sport, football = demo.tournament(
        "football",
        "5-a-side",
        "Nodi Par Football Cup",
        FootballRules(players_per_side=5, max_substitutes=3, period_minutes=20),
        "round_robin",
        "Trophy and a set of jerseys",
    )
    demo.teams(
        sport,
        football,
        ["Nodi Par Rovers", "Bot Tola United", "School Para XI", "Bazar Boys"],
        7,
    )
    matches = demo.fixtures(football)
    demo.football(matches[0], [(4, "A"), (9, "B"), (17, "A")], finish=True)
    demo.football(matches[1], [(6, "B"), (12, "B")], finish=True)
    demo.football(matches[2], [(3, "A"), (11, "B")], finish=False)

    sport, cricket = demo.tournament(
        "cricket",
        "Tennis Ball Cricket",
        "Winter Tape Tennis Cup",
        CricketRules(overs=5, wickets=5, players_per_side=6, bowler_max_overs=1),
        "round_robin",
        "Trophy",
    )
    demo.teams(sport, cricket, ["Uttor Para Tigers", "Dokkhin Para Kings", "Station Road CC"], 6)
    matches = demo.fixtures(cricket)
    demo.cricket(matches[0], None)
    demo.cricket(matches[1], 14)

    sport, badminton = demo.tournament(
        "badminton",
        "Men's Doubles",
        "Lamp Light Badminton Night",
        BadmintonRules(points_to_win=11, max_points=15, interval_at=6, change_ends_at=6),
        "knockout",
        "Two rackets",
    )
    for seed in range(1, 5):
        first, second = demo.player(sport), demo.player(sport)
        pair = create_pair(name="", player_a_id=first.id, player_b_id=second.id)
        db.session.flush()
        add_entry(badminton, entry_type="pair", participant_id=pair.id, seed=seed)
    matches = demo.fixtures(badminton)
    demo.badminton(matches[0], None)
    demo.badminton(matches[1], 15)
