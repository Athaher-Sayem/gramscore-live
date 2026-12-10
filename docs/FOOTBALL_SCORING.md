# Football Scoring

## Scope

The football engine follows the IFAB Laws of the Game 2026/27 as its reference, with configurable local rules. It records a match as an append-only event log, keeps a typed football projection, and serves a dedicated scorer console.

## Match setup

Before kick-off the scorer confirms:

- Side A and side B team entries.
- Starters and substitutes for each side.
- Captain and goalkeeper.
- The ruleset snapshot: players per side, period length, maximum substitutes, extra-time settings, and penalty-shootout settings.

The lineup service requires exactly `players_per_side` starters, no more than `max_substitutes` substitutes, a captain and goalkeeper who are starters, and players who are on the active team roster. Lineups can only change before the match starts.

## Clock model

The clock is server-authoritative and survives page refreshes.

`football_match_state` stores:

- `period`
- `period_length_seconds`
- `period_base_seconds` — total match seconds at the start of the current period
- `accumulated_seconds` — total seconds accumulated while the clock was stopped
- `clock_started_at` — when the clock last started
- `is_clock_running`
- `stoppage_seconds`
- `score_a`, `score_b`
- `shootout_a`, `shootout_b`
- `status`
- `last_event_seq`

Elapsed time is `accumulated_seconds + (now - clock_started_at)` while running. The period clock is elapsed time minus the period base. The scorer console polls the server every five seconds and ticks locally between polls; the server remains authoritative.

## Event types

| Event | Payload | Effect |
|---|---|---|
| `match_start` | — | Starts period 1 and the clock |
| `clock_pause` | — | Stops the clock, status paused |
| `clock_resume` | — | Restarts the clock |
| `period_end` | — | Stops the clock, status interval |
| `period_start` | `period` | Starts the selected period from the current elapsed time |
| `extra_time_start` | — | Starts the next period as extra time |
| `stoppage_time` | `seconds` | Stores the announced stoppage time |
| `full_time` | — | Stops the clock, status completed, computes the winner |
| `goal` | `side`, `player_id`, optional assist | Adds one goal |
| `own_goal` | `side`, `player_id` | Adds one goal to the opposing side |
| `penalty_goal` | `side`, `player_id` | Adds one goal |
| `missed_penalty` | `side`, `player_id` | Records a miss |
| `shootout_goal` | `side`, `player_id` | Adds one shootout goal |
| `shootout_miss` | `side`, `player_id` | Records a shootout miss |
| `yellow_card` | `side`, `player_id` | Records a caution |
| `red_card` | `side`, `player_id` | Records a sending-off |
| `substitution` | `side`, `player_id`, `related_player_id` | Records the player off and the player on |
| `injury` | `side`, `player_id` | Records an injury event |

Side events require `side` to be `A` or `B`. Player events require a player who is in the confirmed lineup for that side.

## Event store, idempotency, and conflicts

Every action creates a `match_event` with:

- `seq` — unique per match
- `client_uuid` — unique per match
- `event_type`
- `payload`
- `actor_id`
- `match_version`

The server locks the match row, checks `expected_version`, applies the event, and increments `match.version` in one transaction. A stale version returns `409 Conflict` with the current state. Replaying the same `client_uuid` returns the original state without applying the event twice.

The typed `football_event` projection records goals, cards, substitutions, injuries, penalties, and shootout events. Statistics are calculated from non-voided projections.

## Undo and correction

Undo creates a compensating `match_event` with `correction_of_id` pointing at the original. The original event and its football projection are marked voided; they remain in the audit history. The score is reduced for goals, own goals, penalty goals, and shootout goals. Cards, substitutions, injuries, and missed penalties are voided without changing the score.

Clock events cannot be undone through the scorer console because reversing a clock transition would invalidate later elapsed time. They require an administrative match correction.

## Statistics

`match_player_stats` returns goals, assists, yellow cards, red cards, and starter status for the match. `career_player_stats` aggregates appearances, starts, goals, assists, cards, wins, draws, and losses from non-voided events and completed matches.

## Scorer console

The console is at `/scorer/matches/<match_id>` and requires an assigned scorer, tournament scorer staff, or an administrator. It provides:

- Large score and clock display.
- Start, pause, resume, period, stoppage, extra-time, and full-time controls.
- Team player buttons and large goal/card/substitution actions.
- Shootout goal and miss controls.
- Event history with per-event undo.
- Online/offline indicator, last sync time, and pending count.
- Player statistics table.

The lineup page is `/scorer/matches/<match_id>/lineups`.

## API

See `docs/API_DOCUMENTATION.md`. The scorer console uses:

- `GET /api/v1/matches/<id>/state`
- `POST /api/v1/football/matches/<id>/events`
- `POST /api/v1/football/matches/<id>/undo`
- `GET /api/v1/football/matches/<id>/stats`

## Limitations

- No VAR or goal-line technology.
- Clock events are not undoable from the console.
- Offline queuing and conflict reconciliation arrive in Phase 9.
- The console currently assumes one primary scorer; multi-device conflict handling is a later phase.
- Public football match pages arrive in Phase 8.
- Browser-level Playwright coverage of the console arrives in Phase 10.
