# Development Log

## 2026-12-10 â€” Phase 1: Project foundation

### Environment verified

- Working directory was empty and was not a Git repository.
- Git 2.47.1, GitHub CLI 2.97.0, authenticated as `Athaher-Sayem`.
- Python 3.12.10 selected (default shell Python is 3.14).
- Docker 29.9.2 with Compose v5.6.1.
- Local PostgreSQL was already listening on port 5432, so the Docker database uses host port **5433** to avoid a conflict.

### Repository

- Private repository: <https://github.com/Athaher-Sayem/gramscore-live>
- Long-lived branches: `main`, `develop`.
- Feature branch for this phase: `feature/01-project-foundation`.
- Local-only scope confirmed with the project owner: no production Dockerfile, Gunicorn, Nginx, HTTPS, or backup automation.

### Research completed before scoring code

- IFAB Laws of the Game 2026/27, effective 1 July 2026.
- MCC Laws of Cricket 2017 Code, 4th Edition 2026, effective 1 October 2026.
- ICC Men's T20I Playing Conditions, effective October 2026.
- BWF Laws of Badminton and the approved 3Ã—15 system, effective 4 January 2027, with 3Ã—21 retained as an alternate.

Sources and implementation notes are in [`SCORING_RULES.md`](SCORING_RULES.md).

### Foundation implemented

- Flask application factory with development, testing, and production configurations.
- SQLAlchemy 2.x, Flask-Migrate, Flask-Babel, Flask-WTF CSRF, Flask-Limiter, and Flask-Login extension registration. Flask-Login is activated in Phase 2 with the User model.
- PostgreSQL 17 through Docker Compose on host port 5433.
- Bengali-first interface with an English selector, compiled gettext catalog, and `Asia/Dhaka` timezone helper.
- Custom lightweight CSS design system, local SVG assets, and no CDN dependencies.
- Public homepage shell with a real empty live-match state, sport overview, error pages, and a `/healthz` database health check.
- Security headers including a strict content security policy, frame denial, and MIME sniffing protection.
- Initial Alembic migration for `application_setting`.
- GitHub Actions workflow for Ruff, migrations, tests, coverage, and an import/route check.

### Verified results

- `pytest -q`: 14 passed.
- `pytest --cov=app`: 86% total coverage.
- `ruff check .`: clean.
- `ruff format --check .`: clean.
- `flask db upgrade`: applied `0fd606bd3e60`.
- `flask db current`: current revision present.
- Health check returns `{"status":"ok","database":"ok"}`.

### Known gaps in this phase

- Live match data, authentication, and sport scoring are not implemented yet.
- The homepage live section intentionally shows an empty state; no fake statistics are used.
- Production deployment is out of scope by project decision.

## 2026-12-10 â€” Phase 2: Authentication and administration

### Branch

- `feature/02-authentication-admin`.

### Implemented

- Organization, User, Role, UserRole, and AuditLog models.
- Scrypt password hashing, username/email login, inactive-account rejection, session rotation, and remember-me support.
- Flask-Login user loader, login/logout routes, safe `next` redirects, and a 10-per-minute login rate limit.
- Super-admin-only user management: list, search, filters, pagination, create, edit, activate/deactivate, and last-admin safeguards.
- Admin dashboard with database-derived user and audit counts.
- Filterable, paginated audit log.
- CLI commands `seed-roles` and `create-admin`.
- Admin layout, login page, Bengali translations, and responsive admin styles.
- Security documentation in `docs/SECURITY.md`.

### Security decisions

- Only super administrators can manage staff accounts; administrators can view the dashboard and audit log.
- A super administrator cannot deactivate themselves, and the last active super administrator or administrator cannot be removed.
- CSRF is enforced on all POST forms; the real login flow was verified against a running server with a CSRF token.
- Inactive accounts are logged out on their next request.

### Verified results

- `pytest -q`: 45 passed.
- `pytest --cov=app`: 88% total coverage.
- `ruff check .` and `ruff format --check .`: clean.
- Migration `11a97328f3de` applied to the development and test databases; `flask db check` reports no pending operations.
- Real server flow: login page 200, valid CSRF login 200, `/admin/users` 200.

### Known gaps

- Password reset, email verification, and multi-factor authentication are not implemented.
- Organizer and scorer portals are not built yet; global roles are in place for later scoped permissions.
- Audit coverage currently focuses on account administration.

## 2026-12-10 â€” Phase 3: Community directory

### Branch

- `feature/03-community-directory`.

### Implemented

- Location hierarchy with division, district, upazila, union/ward, village, and locality types, parent validation, cycle prevention, and archive safeguards.
- Venues with location, venue type, multiple sports, facilities counts, optional photo, and archive status.
- Sport and sport-category management, including idempotent seeding of football, cricket, and badminton defaults.
- Team profiles with sport, home location, manager, colors, founded year, logo, private contact details, and archive status.
- Player profiles with display name, nickname, locality, primary sport, position, optional gender and age category, biography, private contact details, photo, and public visibility.
- Team rosters with jersey numbers, positions, captain and vice-captain uniqueness, active/inactive membership, and removal.
- Reusable badminton pairs with two different active players.
- Reusable image upload service: extension check, Pillow verification, EXIF-stripping re-encode to JPEG, size limit, and UUID filenames.
- Admin pages for locations, venues, sports/categories, teams, rosters, players, and pairs with search, filters, pagination, validation, flash messages, and confirmation prompts.
- Dashboard community counts and sidebar navigation.
- Bengali translations for the new administration chrome.
- `flask seed-sports` CLI command.

### Verified results

- `pytest -q`: 94 passed.
- `pytest --cov=app`: 87% total coverage.
- `ruff check .` and `ruff format --check .`: clean after excluding the one-off translation script from the line-length rule.
- Migration `c8c3039ae2b9` applied to the development database and to a freshly reset test schema.
- Real server check: `/admin/locations/`, `/admin/venues/`, `/admin/sports/`, `/admin/teams/`, `/admin/players/`, and `/admin/pairs/` all return 200 after login.

### Known gaps

- WTForms field labels are currently English while the surrounding administration chrome is Bengali. Wrapping the form labels with `lazy_gettext` is a follow-up.
- Badminton pairs are reusable profiles; tournament scoping and entries arrive in Phase 4.
- Public team and player profile pages arrive in Phase 8.
- Location reference data is not seeded; administrators add their own hierarchy.
- Multi-sport player eligibility is represented by the primary sport and roster membership; a dedicated `player_sport` table is deferred.

## 2026-12-10 â€” Phase 4: Tournaments, rulesets, and fixtures

### Branch

- `feature/04-tournaments-fixtures`.

### Implemented

- Ruleset model with integer versioning, Pydantic-validated JSON config, one default per sport, and seeded presets for 11/7/5-a-side football, T10/T12/T20/custom cricket, and 3Ã—21/3Ã—15 badminton.
- Tournament model with sport, category, organizer, location, venue, ruleset, dates, registration settings, format, status, entry limit, and configurable tiebreak keys.
- Tournament staff assignments and approved-entry management with team, player, and pair entries, seeds, statuses, and duplicate prevention.
- Match, MatchSide, and MatchOfficial models with a ruleset snapshot, version field, score summary, winner, status, venue, scorer, and official assignment.
- Fixture generation for round robin/league, single-elimination knockout with byes and source-match links, and a two-group plus knockout structure.
- Manual fixture creation, match editing, TBD placeholder labels, and knockout slot resolution.
- Standings derived from completed matches for football (points, goal difference), cricket (points, net run rate when overs are available), and badminton (wins, games, points).
- Admin tournament list/form/detail pages, entry and fixture forms, match list/edit pages, and a JSON ruleset editor.
- `flask seed-sports` now seeds sports, categories, and rulesets.
- Bengali translations for the tournament, fixture, and ruleset administration.

### Verified results

- `pytest -q`: 120 passed.
- `pytest --cov=app`: 84% total coverage.
- `ruff check .` and `ruff format --check .`: clean.
- Migration `0964e48f28ec` applied to the development database and to a freshly reset test schema; `flask db check` reports no pending operations.
- Real server check: `/admin/`, `/admin/tournaments/`, `/admin/tournaments/new`, `/admin/matches/`, `/admin/rulesets/`, and `/admin/rulesets/new` all return 200 after login.

### Known gaps

- `league` currently generates a single round robin, not home-and-away fixtures.
- Group-plus-knockout semifinal slots are placeholders until the organizer resolves them from the match edit form.
- Tournament squad eligibility is represented by the team roster; a dedicated `tournament_squad_member` table is deferred.
- Scoped scorer permissions are assigned now but enforced when the scoring consoles land in Phases 5â€“7.
- Standings depend on the `score_summary` convention and are empty until matches are completed by a scorer.
- No public tournament, fixture, or match pages yet; those arrive in Phase 8.

## 2026-12-10 â€” Phase 5: Football scoring

### Branch

- `feature/05-football-scoring`.

### Implemented

- Append-only `match_event` store with per-match sequence, client UUID idempotency, actor, match version, voiding, correction links, and reasons.
- `football_match_state`, `football_lineup`, and typed `football_event` projection tables.
- Pure football engine for clock start/pause/resume, period transitions, extra time, stoppage time, goals, own goals, penalty goals, missed penalties, shootout kicks, cards, substitutions, injuries, and full time.
- Server-authoritative clock that survives refreshes, with period bases and accumulated time.
- Optimistic concurrency with `expected_version` and `409` conflicts.
- Undo as a compensating event: the original event and projection are voided, the score is corrected, and history is preserved.
- Lineup confirmation with starters, substitutes, captain, goalkeeper, roster validation, and ruleset-driven squad sizes.
- Match and career player statistics derived from non-voided events.
- Public state API with ETag/`If-None-Match`, scorer event and undo APIs, and player stats API.
- Dedicated dark, mobile-first football scorer console with large controls, player selection, clock controls, event history, undo, shootout controls, network status, sync time, and player stats.
- Bengali translations for the scorer interface.
- Football scoring and API tests.

### Verified results

- `pytest -q`: 139 passed.
- `pytest --cov=app`: 83% total coverage.
- `ruff check .` and `ruff format --check .`: clean.
- Migration `ba45202982bc` applied to the development database and to a freshly reset test schema; `flask db check` reports no pending operations.
- Integration tests render the scorer console and lineup page and exercise the public state, event, idempotency, conflict, undo, and permission paths.

### Known gaps

- Clock events cannot be undone from the console; an administrative correction workflow is a follow-up.
- No offline event queue or multi-device conflict reconciliation yet; these belong to Phase 9.
- The scorer console JavaScript is not browser-tested with Playwright yet; that is part of Phase 10.
- No public football match page yet; the public state API is ready for Phase 8.
- No VAR or goal-line technology.
- `MatchCorrection` is represented by the compensating event, correction link, and reason rather than a separate table.

## 2026-12-10 — Phase 6: Cricket scoring

### Branch

- `feature/06-cricket-scoring`.

### Implemented

- Typed cricket projections: `cricket_match_state`, `cricket_innings`, `cricket_lineup`, `cricket_delivery`, and `cricket_wicket` linked to the canonical `match_event` log.
- Pure, deterministic ball-by-ball engine with toss-driven innings setup, batting order, opening batters and bowler, and ruleset-driven over and wicket limits.
- Legal-ball accounting: wides, no-balls, and penalty runs do not advance the over; byes and leg byes do.
- Extras handling for wides, no-balls, byes, leg byes, and penalty runs, including batter runs on a no-ball and correct strike rotation.
- Wicket handling for bowled, caught, lbw, run out, stumped, hit wicket, retired hurt, retired out, and other, with fielder validation and explicit bowler credit.
- All-out, overs-completed, and target-reached innings completion; automatic second-innings creation with the target; run, wicket, and tie results.
- Bowler restrictions: no consecutive overs and a ruleset-driven maximum overs per bowler.
- Innings replay from non-voided deliveries, optimistic concurrency with `expected_version`, client UUID idempotency, and append-only audit events.
- Undo as a compensating event, including reversal of the first-innings interval and the second-innings result.
- Batting and bowling scorecards, extras, fall of wickets, recent deliveries, current and required run rates, and available batters and bowlers.
- Public cricket state and scorecard APIs with ETag/`If-None-Match`; scorer delivery and undo APIs.
- Dark, mobile-first cricket scorer console with large run buttons, extras and wicket entry, bowler selection, live scorecards, recent deliveries, undo, and network status.
- Separate match setup and second-innings setup pages.
- Bengali translations for the cricket scorer interface.
- Unit tests for the pure engine and integration tests for setup, scoring, extras, wickets, overs, innings transitions, undo, API flow, permissions, and console rendering.

### Verified results

- `pytest -q`: 177 passed.
- `pytest --cov=app`: 83% total coverage.
- `ruff check .` and `ruff format --check .`: clean.
- Migration `afa4365816a9` applied to the development database; `flask db check` reports no pending operations.
- The test database is created from the SQLAlchemy metadata, so the new cricket tables are exercised by the full suite.

### Known gaps

- No free-hit tracking after a no-ball.
- No DRS, Hawk-Eye, or ball tracking.
- No declarations, follow-ons, multi-day matches, rain interruptions, Duckworth-Lewis-Stern, or super overs.
- A retired-hurt batter cannot return later in the innings; the replacement is permanent.
- No offline delivery queue or multi-device conflict reconciliation yet; these belong to Phase 9.
- The cricket console JavaScript is not browser-tested with Playwright yet; that is part of Phase 10.
- No public cricket match page yet; the public state API is ready for Phase 8.

## 2026-12-10 — Phase 7: Badminton scoring

### Branch

- `feature/07-badminton-scoring`.

### Implemented

- Typed badminton projections: `badminton_match_state`, `badminton_game`, and `badminton_rally`, linked to the canonical `match_event` log.
- Pure, deterministic rally engine for singles and doubles with point scoring, serving side, server, receiver, and service-court rotation.
- Configurable best-of, game target, two-point margin, cap, mid-game interval, and deciding-game change-of-ends thresholds from the ruleset snapshot.
- Game completion, best-of match completion, game breaks, and explicit start-next-game events.
- Event-sourced replay of rally and game-start events, optimistic concurrency with `expected_version`, and client UUID idempotency.
- Undo as a compensating event for rallies and game starts, including reopening a completed game and removing a pending game row.
- Public badminton state API with ETag/`If-None-Match`; scorer rally, game-start, and undo APIs.
- Dedicated dark, mobile-first badminton scorer console with large point buttons, serving indicator, server and receiver, games table, recent rallies, game-break action, and undo.
- Badminton setup page for the first serving side, server, and receiver.
- Bengali translations for the badminton scorer interface.
- Unit tests for service rotation, deuce, the 30-point cap, game breaks, and match completion; integration tests for setup, rallies, game transitions, undo, API flow, permissions, and console rendering.

### Verified results

- `pytest -q`: 203 passed.
- `pytest --cov=app`: 84% total coverage.
- `ruff check .` and `ruff format --check .`: clean.
- Migration `346b84f6aa7a` applied to the development database; `flask db check` reports no pending operations.

### Known gaps

- No instant review or Hawk-Eye.
- The first receiver for later games is chosen deterministically; the console does not ask the receiving side to choose.
- No injury, retirement, disqualification, or walkover workflow.
- No manual service-court correction UI.
- No offline rally queue or multi-device conflict reconciliation yet; these belong to Phase 9.
- The badminton console JavaScript is not browser-tested with Playwright yet; that is part of Phase 10.
- No public badminton match page yet; the public state API is ready for Phase 8.

## 2026-12-10 — Maintenance: typography and security QA

### Implemented

- Bundled the Hind Siliguri font family locally (Bengali, Latin, and Latin Extended subsets for weights 400–700) under the SIL Open Font License, with local `@font-face` rules and `font-src 'self'` compatibility.
- Set Hind Siliguri as the primary interface font so Bengali text renders consistently without a network font request.
- Added sport-aware filtering to the tournament form so category and ruleset choices only show the selected sport.
- Added a clear warning and link when no location exists, because a location is required before a tournament can be created.
- Upgraded Pillow from 11.3.0 to 13.0.0 to remove known vulnerabilities.
- Added `pip-audit` to the development dependencies and CI so dependency vulnerabilities block a green build.

### Verified results

- `pytest -q`: 204 passed.
- `pytest --cov=app`: 84% total coverage.
- `ruff check .` and `ruff format --check .`: clean.
- `pip-audit -r requirements.txt`: no known vulnerabilities.
- `flask db check`: no pending operations.
- Playwright smoke checks covered login, all administration pages, the location and tournament creation flows, the Bengali font load, and the badminton scorer console (rally recording and undo) with no console or page errors.

### Review notes

- The development server runs with the Flask debugger enabled; keep it bound to `127.0.0.1` and do not expose it to a shared network.
- The local super admin password is intentionally simple for local use; change it before sharing the machine or database.
- The app keeps CSRF protection, role-based authorization, security headers, upload re-encoding, and login rate limiting. Scoring mutations require an assigned scorer or administrator.

## 2026-12-27 — Public score pages

### Implemented

- Public home, tournament and match pages for all three sports, refreshed with ETag polling.
- Winners and group places move into later rounds, and are taken out again when a result is undone. Matches that already started are left alone.
- "My matches" for scorers. Before this, a scorer who signed in got a 403 page.
- `flask seed-demo`.

### Changed

- The public state API no longer contains the scorer's username, and hides matches of draft tournaments.
- Undoing a goal after full time now also corrects the stored result text.

### Verified results

- 219 tests passed on PostgreSQL 18.
- In a browser: a goal entered by the scorer appeared on an open spectator page within 2 seconds; no sideways scrolling at 360 px in Bangla or English; the "connection lost" message appears and clears.

### Known gaps

- No public player or team pages.
- The Bangla texts have not been read by a native speaker.
- Not tested with many spectators at once.

## 2026-12-27 — Scoring without a connection

### How it works

- `score_queue.js` keeps each action in the browser until the server confirms it. Every action has its own id and the server ignores an id it already saved, so sending again is safe.
- Football actions are sent with their age in seconds, so a late goal gets the minute in which it was pressed. An age is used, not a clock time, because phone clocks can be wrong.
- If someone else changed the match, or the server refuses a waiting action, sending stops and the scorer decides.

### Verified results

- 220 Python tests and 9 JavaScript tests passed.
- In a browser with the network off: football, badminton and cricket actions waited and were counted once after reconnecting. A goal whose answer was lost was sent twice and counted once. A waiting point survived closing the page.

### Known gaps

- The scoring page must be open before the connection drops.
- The football clock on the screen does not react to waiting clock actions until they are sent.
- Not tested on a real phone or with two scorers on one match.
