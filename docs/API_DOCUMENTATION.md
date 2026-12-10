# API Documentation

## Conventions

- Base path: `/api/v1`.
- JSON requests and responses unless noted.
- Errors use `{"error": {"code": "machine_code", "message": "Human-readable message"}}`.
- Authentication uses the existing Flask-Login session. State-changing requests require the `X-CSRFToken` header with the token rendered in the scorer page's `meta[name="csrf-token"]`.
- The public state endpoint is read-only and does not require an account.
- The API is versioned. Breaking changes require a new path version.

## Health

### `GET /healthz`

Returns `200` with:

```json
{"status": "ok", "database": "ok", "app": "GramScore", "version": "0.1.0"}
```

Returns `503` with `status: error` and `database: unavailable` when the database check fails. The response is not cached.

### `GET /api/v1/health`

The same payload under the versioned API path.

## Football match state

### `GET /api/v1/matches/<match_id>/state`

Public read endpoint for a football match.

Response fields:

```json
{
  "match": {"id": 1, "slug": "final", "status": "live", "version": 7, "tournament": "Gram Cup", "round": "Final"},
  "sides": {"A": {"display_name": "South Para FC", "entry_id": 3}, "B": {"display_name": "North Para FC", "entry_id": 4}},
  "score": {"a": 2, "b": 1},
  "shootout": {"a": 0, "b": 0},
  "clock": {"period": 2, "elapsed_seconds": 4020, "period_elapsed_seconds": 1320, "is_running": true, "stoppage_seconds": 0, "minute": 68, "clock": "22:00"},
  "status": "live",
  "stats": [],
  "events": [],
  "lineups": [],
  "server_time": "2026-12-10T12:00:00+00:00",
  "etag": "W/\"match-1-v7\""
}
```

The response includes an `ETag` header. Send `If-None-Match` with the previous value; an unchanged match returns `304 Not Modified`. The state response is not cached by browsers (`Cache-Control: no-cache`).

## Football events

### `POST /api/v1/football/matches/<match_id>/events`

Requires a signed-in scorer, tournament scorer, or administrator.

Request:

```json
{
  "client_uuid": "8c4b3e6e-6b7a-4f1e-9b0a-2f7c5d3e1a90",
  "expected_version": 6,
  "event_type": "goal",
  "payload": {"side": "A", "player_id": 12, "related_player_id": 9}
}
```

Rules:

- `client_uuid` must be unique per match. Replaying it returns the current state without applying the event twice.
- `expected_version` must match the current `match.version`. A stale value returns `409` with `state` containing the current server state.
- `event_type` must be a supported football event.
- Side events require `side` to be `A` or `B`.
- Player events require a player in the confirmed lineup for that side.
- The server computes the minute and period.

Responses:

- `200` with the updated state.
- `400` for invalid events.
- `401` when not signed in.
- `403` when the user is not assigned to the match.
- `409` for a version conflict, with `error` and `state`.

## Undo

### `POST /api/v1/football/matches/<match_id>/undo`

Request:

```json
{
  "client_uuid": "a2f4b1c3-7d8e-4a90-9f2b-1c3d5e7f9a01",
  "expected_version": 8,
  "target_event_id": 41,
  "reason": "Wrong player selected"
}
```

The target event is voided, a compensating `undo` event is created, and the score is corrected. The original event remains in the audit history. Clock events cannot be undone through this endpoint.

Responses match the event endpoint.

## Football statistics

### `GET /api/v1/football/matches/<match_id>/stats`

Public endpoint returning:

```json
{"stats": [{"player_id": 12, "player_name": "Rahim", "side": "A", "starter": true, "goals": 1, "assists": 0, "yellow_cards": 0, "red_cards": 0}]}
```

## Cricket match state

### `GET /api/v1/cricket/matches/<match_id>/state`

Public read endpoint for a cricket match. The response includes:

```json
{
  "match": {"id": 9, "slug": "final", "status": "live", "version": 14, "tournament": "Gram Cup", "round": "Final"},
  "state": {"status": "live", "innings_number": 1, "target": null, "toss_winner_side": "A", "toss_decision": "bat"},
  "sides": {"A": {"display_name": "South Para XI", "entry_id": 3}, "B": {"display_name": "North Para XI", "entry_id": 4}},
  "score": {"a": {"runs": 87, "wickets": 3, "overs": "12.4", "balls_per_over": 6}, "b": {"runs": 0, "wickets": 0, "overs": "0.0", "balls_per_over": 6}},
  "scorecard": {
    "innings": {"number": 1, "batting_side": "A", "bowling_side": "B", "runs": 87, "wickets": 3, "overs": "12.4", "target": null, "status": "in_progress"},
    "batting": [],
    "bowling": [],
    "extras": {"wides": 2, "no_balls": 1, "byes": 0, "leg_byes": 1, "penalty": 0, "total": 4},
    "fall_of_wickets": [],
    "recent": [],
    "current": {"striker_id": 31, "non_striker_id": 32, "bowler_id": 45, "striker": "Rahim", "non_striker": "Karim", "bowler": "Sajid", "required_runs": null, "required_balls": 44, "current_run_rate": 6.86, "required_run_rate": null, "last_bowler_id": 44},
    "available_batters": [[33, "Nasir"]]
  },
  "lineups": [],
  "available_bowlers": [[45, "Sajid"]],
  "server_time": "2026-12-10T12:00:00+00:00",
  "etag": "W/\"cricket-9-v14\""
}
```

The response includes an `ETag` header. Send `If-None-Match` with the previous value; an unchanged match returns `304 Not Modified`. The state response is not cached by browsers (`Cache-Control: no-cache`).

### `GET /api/v1/cricket/matches/<match_id>/scorecard`

Returns `{"scorecard": {...}}` with the same scorecard object. It does not require authentication.

## Cricket deliveries

### `POST /api/v1/cricket/matches/<match_id>/deliveries`

Requires a signed-in scorer, tournament scorer, or administrator.

Request:

```json
{
  "client_uuid": "8c4b3e6e-6b7a-4f1e-9b0a-2f7c5d3e1a90",
  "expected_version": 13,
  "payload": {
    "runs_batter": 2,
    "extras_type": "no_ball",
    "extras_runs": 1,
    "is_wicket": false,
    "new_bowler_id": 46
  }
}
```

Payload fields:

- `runs_batter` — 0 to 6; must be 0 for wides, byes, leg byes, and penalty runs.
- `extras_type` — `wide`, `no_ball`, `bye`, `leg_bye`, `penalty`, or `null`.
- `extras_runs` — extra runs; at least one for every extra type.
- `is_wicket`, `wicket_type`, `dismissed_player_id`, `fielder_id`, `new_batter_id` — wicket details.
- `new_bowler_id` — required when the previous over is complete; the same bowler cannot bowl consecutive overs.

Rules:

- `client_uuid` must be unique per match. Replaying it returns the current state without applying the delivery twice.
- `expected_version` must match the current `match.version`. A stale value returns `409` with `state`.
- A wide, no-ball, or penalty delivery does not count as a legal ball.
- A new batter is required after a wicket unless the wicket ends the innings.
- Only a run out or stumping is allowed on a wide or no-ball.

Responses match the football event endpoint.

## Cricket undo

### `POST /api/v1/cricket/matches/<match_id>/undo`

Request:

```json
{
  "client_uuid": "a2f4b1c3-7d8e-4a90-9f2b-1c3d5e7f9a01",
  "expected_version": 14,
  "reason": "Wrong runs recorded"
}
```

The last non-voided delivery is voided, a compensating `undo` event is created, and the innings is replayed. Undoing the final ball of the first innings removes the pending second innings; undoing the final ball of the second innings clears the match result.

Responses match the delivery endpoint.

## Badminton match state

### `GET /api/v1/badminton/matches/<match_id>/state`

Public read endpoint for a badminton match. The response includes:

```json
{
  "match": {"id": 11, "slug": "final", "status": "live", "version": 9, "tournament": "Gram Cup", "round": "Final", "result_summary": null},
  "state": {
    "status": "live",
    "current_game": 2,
    "games_a": 1,
    "games_b": 0,
    "points_a": 7,
    "points_b": 4,
    "serving_side": "A",
    "server_player_id": 31,
    "receiver_player_id": 45,
    "server": "Rahim",
    "receiver": "Sajid",
    "interval_state": false,
    "change_ends_state": false,
    "game_break": false,
    "game_winner": null,
    "match_winner": null
  },
  "sides": {
    "A": {"display_name": "Rahim / Karim", "entry_id": 3, "entry_type": "pair", "players": [{"id": 31, "name": "Rahim"}, {"id": 32, "name": "Karim"}]},
    "B": {"display_name": "Sajid / Nasir", "entry_id": 4, "entry_type": "pair", "players": [{"id": 45, "name": "Sajid"}, {"id": 46, "name": "Nasir"}]}
  },
  "games": [{"game_number": 1, "points_a": 21, "points_b": 18, "winner_side": "A", "status": "completed"}],
  "recent": [],
  "score": {"a": {"games": 1, "points": 7}, "b": {"games": 0, "points": 4}},
  "server_time": "2026-12-10T12:00:00+00:00",
  "etag": "W/\"badminton-11-v9\""
}
```

The response includes an `ETag` header. Send `If-None-Match` with the previous value; an unchanged match returns `304 Not Modified`. The state response is not cached by browsers (`Cache-Control: no-cache`).

## Badminton rallies

### `POST /api/v1/badminton/matches/<match_id>/rallies`

Requires a signed-in scorer, tournament scorer, or administrator.

Request:

```json
{
  "client_uuid": "8c4b3e6e-6b7a-4f1e-9b0a-2f7c5d3e1a90",
  "expected_version": 8,
  "scoring_side": "A"
}
```

Rules:

- `scoring_side` must be `A` or `B`.
- The side that wins the rally adds one point and serves next.
- The engine updates the server, receiver, and service courts.
- A rally is rejected while a game break is active or after the match is complete.
- `client_uuid` must be unique per match. Replaying it returns the current state without applying the rally twice.
- `expected_version` must match the current `match.version`. A stale value returns `409` with `state`.

## Badminton game start

### `POST /api/v1/badminton/matches/<match_id>/games/start`

Request:

```json
{"client_uuid": "a2f4b1c3-7d8e-4a90-9f2b-1c3d5e7f9a01", "expected_version": 12}
```

Starts the next game after a game break, creates the game row, and clears the break flag.

## Badminton undo

### `POST /api/v1/badminton/matches/<match_id>/undo`

Request:

```json
{
  "client_uuid": "a2f4b1c3-7d8e-4a90-9f2b-1c3d5e7f9a01",
  "expected_version": 13,
  "reason": "Wrong side"
}
```

Voids the last rally or game-start event and replays the remaining events. Undoing a game-winning rally reopens the game; undoing a game start returns to the game break.

## Authentication errors

The scorer API returns JSON rather than HTML redirects:

- `401` when the session is not authenticated.
- `403` when the session is authenticated but the user is not assigned to the match.

## Not yet implemented

Public tournament APIs and the offline synchronization endpoints are added in their respective phases. The public football, cricket, and badminton state endpoints are already suitable for the Phase 8 live match pages.
