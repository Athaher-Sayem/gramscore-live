# Badminton Scoring

## Scope

The badminton engine follows the BWF Laws of Badminton rally-point system, with configurable game targets, margins, caps, intervals, and change-of-ends thresholds. It records every rally as an append-only `match_event`, keeps typed game and rally projections, and serves a dedicated scorer console.

Both 3×21 and 3×15 formats are supported through the ruleset snapshot on the match:

- `best_of` — odd number of games, normally 3.
- `points_to_win` — 21 or 15.
- `win_by` — normally 2.
- `max_points` — 30 or 21.
- `interval_at` — 11 or 8.
- `change_ends_at` — 11 or 8.

## Match setup

Badminton matches use player or pair entries. Team entries are rejected. Before the first rally the scorer confirms:

- The first serving side.
- The first server, who must be on the serving side.
- The first receiver, who must be on the receiving side.

Singles sides have one player; doubles sides have two. The first server starts in the right service court; their partner, if any, starts in the left court. The first receiver starts in the right court of the receiving side.

## Rally scoring

The side that wins a rally adds one point and serves next. The engine tracks the serving side, the server, the receiver, and both sides' right and left court assignments.

- When the serving side wins, it keeps the same server and swaps its court assignments. The receiver becomes the opponent in the server's new court.
- When the receiving side wins, it does not swap courts. The new server is the player in the court matching the new score parity, and the receiver is the opponent in the same court.
- In singles the two court positions are the same player, so the serve simply passes to the rally winner.

This model reproduces the doubles rotation: the serve passes to the correct partner, the same server continues after a serving-side win, and the receiver alternates correctly as the score parity changes.

## Games and match

A game is won when a side:

- Reaches `points_to_win` with at least a `win_by` lead, or
- Reaches `max_points` (the cap).

Examples for 3×21: 21–19 wins, 21–20 does not, 22–20 wins, 29–29 is won by the next point at 30–29.

When a game ends:

- The game row is completed with its winner and final points.
- The match score is updated.
- If a side has won more than half of `best_of`, the match is completed and the winner is stored.
- Otherwise the next game is prepared with 0–0, the previous game's winner serving first, and a game break. The scorer must start the next game before recording another rally.

The engine also exposes informational flags:

- `interval_state` when the leading score first reaches `interval_at`.
- `change_ends_state` when the deciding game first reaches `change_ends_at`.

## Event store, idempotency, and conflicts

Every rally creates a `match_event` with a per-match sequence, client UUID, actor, payload, and match version. The service locks the match row, checks `expected_version`, replays the non-voided rally and game-start events, applies the new rally, updates the projections, and increments the version in one transaction.

A stale version returns `409 Conflict` with the current state. Replaying the same `client_uuid` returns the current state without applying the rally twice.

The pure engine in `app/services/scoring/badminton.py` is deterministic. The same setup and event list always produce the same points, games, serve, and court state.

## Undo and correction

Undo creates a compensating `match_event` with `correction_of_id` pointing at the last rally or game-start event. The event and its rally projection are marked voided; nothing is deleted.

- Undoing a normal rally restores the previous points and serve.
- Undoing a game-winning rally reopens the completed game and clears the game break.
- Undoing a game-start removes the pending game row and returns the match to the game break.

## Scorer console

The console is at `/scorer/badminton/matches/<match_id>` and requires an assigned scorer, tournament scorer staff, or an administrator. The shared `/scorer/matches/<match_id>` entry point redirects badminton matches to this console.

It provides:

- Games won and current points for both sides.
- A serving-side indicator and the current server and receiver.
- Large point buttons for each side.
- A game-break banner with a start-next-game action.
- Interval and change-ends banners.
- A games table and recent rally history.
- Undo for the last rally or game start.
- Online/offline indicator, last sync time, and five-second polling with ETags.

The setup page is `/scorer/badminton/matches/<match_id>/setup`.

## API

See `docs/API_DOCUMENTATION.md`. The console uses:

- `GET /api/v1/badminton/matches/<id>/state`
- `POST /api/v1/badminton/matches/<id>/rallies`
- `POST /api/v1/badminton/matches/<id>/games/start`
- `POST /api/v1/badminton/matches/<id>/undo`

## Limitations

- No instant review or Hawk-Eye.
- The first receiver for the second and third games is chosen deterministically; the console does not ask the receiving side to choose.
- Service court positions are tracked from the initial first server and receiver; there is no manual court correction UI.
- No injury, retirement, disqualification, or walkover workflow.
- Offline queuing and multi-device conflict reconciliation arrive in Phase 9.
- Public badminton match pages arrive in Phase 8.
- Browser-level Playwright coverage of the console arrives in Phase 10.
