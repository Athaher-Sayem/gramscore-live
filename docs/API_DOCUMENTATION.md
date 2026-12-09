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

## Authentication errors

The scorer API returns JSON rather than HTML redirects:

- `401` when the session is not authenticated.
- `403` when the session is authenticated but the user is not assigned to the match.

## Not yet implemented

Cricket and badminton scoring APIs, public tournament APIs, and the offline synchronization endpoints are added in their respective phases. The public football state endpoint is already suitable for the Phase 8 live match page.
