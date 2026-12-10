# Cricket Scoring

## Scope

The cricket engine follows the MCC Laws of Cricket and standard limited-overs practice as its reference, with configurable local rules. It records every delivery as an append-only `match_event`, keeps typed innings, delivery, and wicket projections, and serves a dedicated scorer console.

Supported formats are limited-overs matches with one or two innings, a configurable ball count per over, a wickets limit, and a target chase. The ruleset snapshot on the match supplies `overs`, `balls_per_over`, `wickets`, `players_per_side`, and `bowler_max_overs`.

## Match setup

Before the first ball the scorer confirms:

- The playing XI for each side, in batting order.
- The toss winner and the decision to bat or bowl.
- The opening striker, non-striker, and bowler.
- Captain and wicketkeeper flags for each side.

Lineups must contain exactly `players_per_side` active roster players. The opening batters must be in the batting lineup and the opening bowler must be in the fielding lineup. The toss decides which side bats first. Setup is only available before the match starts.

The second innings is created automatically when the first innings ends. Its openers and first bowler are confirmed through a separate setup page; the target is the first-innings total plus one.

## Innings model

`cricket_match_state` tracks the current innings, innings number, target, toss, status, and the last event sequence.

`cricket_innings` stores the batting and bowling sides, openers, ruleset limits, and projected totals:

- `runs`, `wickets`, `legal_balls`
- `wides`, `no_balls`, `byes`, `leg_byes`, `penalty_runs`
- `status`: `pending_setup`, `in_progress`, `all_out`, `overs_completed`, or `target_reached`
- `started_at`, `ended_at`

Overs are displayed as `legal_balls // balls_per_over` plus the remaining legal balls, for example `4.3`.

## Delivery model

Each delivery stores:

- The over and ball number at the time of the delivery.
- The striker, non-striker, and bowler.
- Batter runs and the extra type and runs.
- Whether the ball was legal.
- Whether a wicket fell and who replaced the dismissed batter.
- A link to the canonical `match_event`.

The ball number is the next legal ball. A wide, no-ball, or penalty delivery does not increment `legal_balls` and therefore does not advance the over. Byes and leg byes are legal balls.

## Extras

| Extra | Legal ball | Batter runs | Runs added | Strike rotation |
|---|---|---|---|---|
| Wide | No | Not allowed | `extras_runs` | On odd total after the penalty |
| No-ball | No | Allowed | `runs_batter + extras_runs` | On odd total after the penalty |
| Bye | Yes | Not allowed | `extras_runs` | On odd total |
| Leg bye | Yes | Not allowed | `extras_runs` | On odd total |
| Penalty | No | Not allowed | `extras_runs` | No |

A wide or no-ball requires at least one penalty run. Byes, leg byes, and penalty runs require at least one run.

## Wickets

Supported wicket types are `bowled`, `caught`, `lbw`, `run_out`, `stumped`, `hit_wicket`, `retired_hurt`, `retired_out`, and `other`.

- The dismissed player must be the striker or non-striker.
- A caught, run-out, or stumped dismissal requires a fielder from the bowling lineup.
- A new batter is required unless the wicket ends the innings (all out, overs complete, or target reached).
- `retired_hurt` replaces the batter without adding a wicket.
- Bowler credit is stored explicitly: bowled, caught, lbw, stumped, and hit wicket are credited; run out and retired dismissals are not.
- Only a run out or stumping is allowed on a wide or no-ball.

The wicket projection records the dismissed player, wicket type, credited bowler, fielder, the batter's runs at dismissal, and the team total at dismissal.

## Strike, overs, and completion

The strike rotates after an odd number of runs, at the end of a legal over, and according to the extra rules above. At the end of an over the bowler is cleared and the previous bowler cannot bowl the next over. A bowler's legal-ball count is checked against `bowler_max_overs`.

An innings ends when:

- The wickets limit is reached (`all_out`).
- The legal-ball limit is reached (`overs_completed`).
- The chasing side reaches the target (`target_reached`).

When the first innings ends, a second innings is created with `pending_setup` status and the target. When the second innings ends, the match is completed and the result is stored:

- Win by wickets when the target is reached.
- Win by runs when the side batting second falls short.
- Tie when the scores are level.

## Event store, idempotency, and conflicts

Every delivery creates a `match_event` with a per-match sequence, client UUID, actor, payload, and match version. The service locks the match row, checks `expected_version`, applies the delivery to a replay of the current innings, updates the projections, and increments the version in one transaction.

A stale version returns `409 Conflict` with the current state. Replaying the same `client_uuid` returns the current state without applying the delivery twice.

The pure engine in `app/services/scoring/cricket.py` is deterministic: the same innings setup and non-voided delivery list always produce the same state. The service replays that list for every payload instead of trusting mutable counters.

## Undo and correction

Undo creates a compensating `match_event` with `correction_of_id` pointing at the delivery event. The delivery and wicket projections are marked voided; nothing is deleted. The innings is replayed from the remaining non-voided deliveries.

Undo also reverses innings transitions:

- If the last ball of the first innings is undone, the pending second innings is removed and the first innings returns to `in_progress`.
- If the last ball of the second innings is undone, the match returns to `live` and the result fields are cleared.

## Scorecard

The state payload derives:

- Batting rows: runs, balls faced, fours, sixes, strike rate, dismissal text, and not-out status.
- Bowling rows: overs, maidens, runs conceded, wickets, economy, wides, and no-balls.
- Extras, fall of wickets, recent deliveries, current run rate, required run rate, and the available batters and bowlers.

Balls faced exclude wides and include no-balls. Bowling runs concede batter runs plus wides and no-balls; byes and leg byes are not charged to the bowler. A maiden requires a complete over with no runs charged to the bowler.

## Scorer console

The console is at `/scorer/cricket/matches/<match_id>` and requires an assigned scorer, tournament scorer staff, or an administrator. The shared `/scorer/matches/<match_id>` entry point redirects cricket matches to this console.

It provides:

- Innings score, overs, target, required runs and balls, and run rates.
- Current striker, non-striker, and bowler with live figures.
- Large 0–6 run buttons, extra selection, wicket entry, and incoming batter selection.
- Bowler selection at the start of each over.
- Recent deliveries and full batting and bowling scorecards.
- Undo for the last delivery with a reason.
- Online/offline indicator, last sync time, and five-second polling with ETags.

Setup pages:

- `/scorer/cricket/matches/<match_id>/setup`
- `/scorer/cricket/matches/<match_id>/innings/setup`

## API

See `docs/API_DOCUMENTATION.md`. The console uses:

- `GET /api/v1/cricket/matches/<id>/state`
- `GET /api/v1/cricket/matches/<id>/scorecard`
- `POST /api/v1/cricket/matches/<id>/deliveries`
- `POST /api/v1/cricket/matches/<id>/undo`

## Limitations

- No free-hit tracking after a no-ball.
- No DRS, Hawk-Eye, or ball tracking.
- No declarations, follow-ons, or multi-day match scheduling.
- Rain interruptions, Duckworth-Lewis-Stern, and super overs are not modelled.
- A retired-hurt batter cannot return later in the innings; the current model treats the replacement as permanent.
- Offline queuing and multi-device conflict reconciliation arrive in Phase 9.
- Public cricket match pages arrive in Phase 8.
- Browser-level Playwright coverage of the console arrives in Phase 10.
