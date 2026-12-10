# Scoring Rules Research

Research date: 2026-12-10.

This document records the official sources used for each scoring engine and the policy for local variations. It is a reference for implementation and tests, not a claim that every community match uses professional regulations. GramScore ships standard presets and lets organizers configure local rules.

## Source policy

1. Each sport has a versioned ruleset. The ruleset version and a full JSON snapshot are stored on every match.
2. A completed match keeps the rules it was played under, even if the default preset changes later.
3. Local variations are first-class: overs, period lengths, players per side, penalties, caps, and tiebreakers are configurable.
4. Where a rule is not implemented, the limitation is documented rather than silently approximated.

## Football

Primary source: The IFAB, *Laws of the Game 2026/27*, effective 1 July 2026.
<https://www.theifab.com/laws-of-the-game-documents>

Key rules used by the engine:

| Area | Standard rule | GramScore handling |
|---|---|---|
| Players | 11 per side; a match is not continued if a side has fewer than 7 | Configurable players per side for 5-a-side, 7-a-side, and custom formats; minimum is configurable |
| Duration | Two 45-minute halves; 15-minute half-time interval | Configurable period count and length; half-time length configurable |
| Added time | Referee decides additional time per period | Scorer can add stoppage time per period |
| Extra time | Two 15-minute periods where competition rules require it | Optional; configurable |
| Penalty shootout | Kicks from the penalty mark after a draw where required | Optional; separate shootout score |
| Goals | Goal, own goal, penalty goal | Recorded with scorer, team, minute, period, and optional assist |
| Cards | Yellow and red cards | Recorded per player; second yellow produces a red in the UI flow |
| Substitutions | Competition rules set the number and windows | Configurable substitution limit and windows |
| Clock | Match time is controlled by the referee, not wall-clock duration | Server stores period, running state, accumulated seconds, and stoppage time; the client renders from server state |

Local presets are examples, not official claims: 11-a-side 2×45, 7-a-side 2×25, 5-a-side 2×20. Organizers can edit them.

## Cricket

Primary sources:

- MCC, *The Laws of Cricket, 2017 Code, 4th Edition 2026*, effective 1 October 2026.
  <https://www.lords.org/mcc/the-laws-of-cricket>
- ICC, *Men's Twenty20 International Playing Conditions*, effective October 2026.
  <https://www.icc-cricket.com/about/cricket/rules-and-regulations/playing-conditions>

Key rules used by the engine:

| Area | Standard rule | GramScore handling |
|---|---|---|
| Over | Six legal deliveries | Configurable balls per over for local formats |
| T20I innings | 20 overs, 11 players | T10, T12, T20, and custom overs/players |
| No-ball | One-run penalty and the delivery does not count as a legal ball; batter scoring and dismissal rules apply | Configurable penalty; delivery flagged so it never advances the legal-ball count |
| Wide | One-run penalty and the delivery does not count as a legal ball | Configurable penalty; delivery flagged so it never advances the legal-ball count |
| Byes and leg byes | Runs credited to the team, not the batter; legal ball | Recorded separately from batter runs |
| Boundaries | Four and six | Recorded as batter runs and boundary counts |
| Dismissals | Bowled, caught, LBW, run out, stumped, hit wicket, retired hurt/out, and other supported types | Bowler credit is applied only where the Laws award it; run outs and retired dismissals are handled separately |
| Strike rotation | Batters change ends on odd runs and at the end of an over | Calculated from deliveries; manual correction available |
| Over completion | Six legal balls, then a new over from the other end | Derived from legal deliveries; bowler cannot bowl consecutive overs |
| Bowler limit | T20I: maximum four overs per bowler | Configurable as a percentage or fixed overs |
| Free hit | T20I playing condition after a no-ball, with exceptions | Optional per competition |
| Result | Target achieved, all out, overs completed, tie, abandonment | Derived from innings state; DLS is not implemented |

The 2026 MCC edition and October 2026 ICC conditions are the reference for standard presets. Community rules such as tennis-ball cricket, single-bowler limits, and custom wide/no-ball penalties are configuration, not hardcoded exceptions.

## Badminton

Primary sources:

- BWF, *Laws of Badminton*, current version 5.0 (3×21), and version 6.0 effective 4 January 2027 (3×15).
  <https://corporate.bwfbadminton.com/statutes/>
- BWF, "Key Changes Under the 3×15 Scoring System", 26 April 2026.
  <https://bwfbadminton.com/news-single/2026/04/26/key-changes-under-the-3x15-scoring-system>

Key rules used by the engine:

| Rule | 3×21 standard | 3×15 standard from 4 January 2027 |
|---|---|---|
| Match format | Best of three games | Best of three games |
| Game target | 21 points | 15 points |
| Two-point lead from | 20-all | 14-all |
| Maximum game score | 30 (at 29-all, next point wins) | 21 (at 20-all, next point wins) |
| Mid-game interval | Leading score reaches 11 | Leading score reaches 8 |
| Deciding-game change of ends | First side to 11 | First side to 8 |
| Interval between games | 120 seconds | 120 seconds |
| Serve after a game | Winner of the previous game serves first | Winner of the previous game serves first |

Both systems are shipped. 3×21 remains an approved alternate after January 2027, and organizers may define custom targets, margins, and caps. The engine reads target, margin, cap, interval, and change-of-ends thresholds from the ruleset rather than hardcoding 21 or 15.

Service tracking rules:

- Rally-point scoring: the side that wins a rally adds one point and serves next.
- Singles: the server serves from the right service court when their score is even and the left court when odd; the receiver is the player diagonally opposite.
- Doubles: the serving side chooses the first server and the receiving side chooses the first receiver; service courts follow score parity; the serving side keeps the same server while it wins rallies, with the service court changing as its score changes.
- The engine records the serving side and server for every rally so a correction can rebuild the state deterministically.

## Rules not implemented in the first release

- Duckworth-Lewis-Stern calculations.
- DRS and third-umpire reviews.
- Football VAR.
- Badminton instant review.
- Multi-day cricket declarations and follow-ons.
- Competition-specific disciplinary panels and appeals.

These are documented limitations. The core scoring engines do not pretend to support them.

## Test references

Scoring tests are derived from these sources and from the configurable ruleset, not from hardcoded professional assumptions. Each test case names the rule it protects, for example: "a wide does not advance the legal-ball count" or "a 15-point game at 20-all is won by the next point."
