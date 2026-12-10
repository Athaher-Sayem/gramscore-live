# Database Design

## 1. Conventions

- PostgreSQL 17 is the reference database. SQLite is an optional local convenience only.
- Integer primary keys for internal joins. Public pages use unique slugs.
- All timestamps are stored in UTC with timezone-aware columns. Display uses `Asia/Dhaka` by default.
- Enumerations are stored as short strings validated by Python enums and service checks. This keeps Alembic migrations readable.
- JSON columns use `JSON` with a PostgreSQL `JSONB` variant. JSON payloads are validated by Pydantic before storage.
- Master data is archived with `is_active`; match, event, and audit data is never hard-deleted.
- Foreign keys use explicit `ondelete` behavior. Reference data uses `RESTRICT`; dependent event rows use `CASCADE` only where the parent cannot exist without them.
- Constraint naming follows a SQLAlchemy naming convention so Alembic generates stable names.
- Every schema change goes through a migration.

## 2. Identity and access

### `organization`

| Column | Type | Notes |
|---|---|---|
| id | integer PK | |
| name | varchar(160) | required |
| slug | varchar(180) | unique |
| description | text | |
| logo_path | varchar(255) | private storage path |
| contact_email | varchar(255) | private |
| contact_phone | varchar(32) | private |
| is_active | boolean | default true |
| created_at, updated_at | timestamptz | |

### `user`

| Column | Type | Notes |
|---|---|---|
| id | integer PK | |
| username | varchar(80) | unique, case-insensitive lookup |
| email | varchar(255) | unique, private |
| password_hash | varchar(255) | required |
| full_name | varchar(160) | |
| phone | varchar(32) | private |
| locale | varchar(5) | `bn` or `en` |
| organization_id | FK organization | nullable |
| is_active | boolean | default true |
| is_superadmin | boolean | default false |
| last_login_at | timestamptz | |
| created_at, updated_at | timestamptz | |

### `role`, `user_role`

- `role`: id, name unique, description.
- `user_role`: id, user_id, role_id, unique `(user_id, role_id)`.

Seeded roles: `super_admin`, `admin`, `organizer`, `team_manager`, `scorer`, `referee`.

Scoped permissions live in `tournament_staff` and `match_official`, not in global roles.

## 3. Community

### `location`

Self-referential hierarchy: division → district → upazila → union/ward → village/locality.

| Column | Type | Notes |
|---|---|---|
| id | integer PK | |
| parent_id | FK location | nullable for divisions |
| name | varchar(160) | required |
| name_bn | varchar(160) | optional |
| location_type | varchar(32) | division, district, upazila, union, ward, village, locality |
| code | varchar(32) | optional official code |
| is_active | boolean | default true |
| created_at, updated_at | timestamptz | |

Indexes: `parent_id`, `location_type`, `(parent_id, location_type)`.

### `venue`

| Column | Type | Notes |
|---|---|---|
| id | integer PK | |
| name | varchar(160) | required |
| slug | varchar(180) | unique |
| venue_type | varchar(32) | field, ground, court, hall, other |
| location_id | FK location | required |
| address | varchar(255) | |
| description | text | |
| photo_path | varchar(255) | |
| facilities | jsonb | e.g. football fields, badminton courts |
| is_active | boolean | default true |
| created_at, updated_at | timestamptz | |

### `venue_sport`

- id, venue_id, sport_id, unique `(venue_id, sport_id)`.

### `sport`, `sport_category`

- `sport`: id, code unique (`football`, `cricket`, `badminton`), name, name_bn, icon, sort_order, is_active.
- `sport_category`: id, sport_id, name, name_bn, participant_type (`team`, `individual`, `pair`), default_players_per_side, default_ruleset_id nullable, sort_order, is_active. Unique `(sport_id, name)`.

### `team`

| Column | Type | Notes |
|---|---|---|
| id | integer PK | |
| sport_id | FK sport | required |
| organization_id | FK organization | nullable |
| name | varchar(160) | required |
| short_name | varchar(40) | |
| slug | varchar(180) | unique |
| logo_path | varchar(255) | |
| color_primary, color_secondary | varchar(7) | hex colors |
| home_location_id | FK location | nullable |
| founded_year | smallint | nullable |
| manager_id | FK user | nullable |
| coach_name | varchar(160) | nullable |
| contact_phone, contact_email | varchar | private |
| description | text | |
| is_active | boolean | default true |
| created_at, updated_at | timestamptz | |

### `player`

| Column | Type | Notes |
|---|---|---|
| id | integer PK | |
| full_name | varchar(160) | required |
| display_name | varchar(160) | required |
| nickname | varchar(80) | |
| slug | varchar(180) | unique |
| photo_path | varchar(255) | |
| primary_location_id | FK location | nullable |
| primary_sport_id | FK sport | nullable |
| position | varchar(80) | |
| gender | varchar(16) | nullable, only where required |
| age_category | varchar(32) | nullable |
| biography | text | |
| contact_phone, contact_email | varchar | private, never public |
| is_public | boolean | default true |
| is_active | boolean | default true |
| created_at, updated_at | timestamptz | |

Do not enforce global uniqueness on player names. The slug is unique, with a numeric suffix when needed.

### `player_sport` (deferred)

- Planned for multi-sport eligibility: id, player_id, sport_id, position, is_primary, unique `(player_id, sport_id)`.
- Phase 3 uses `player.primary_sport_id` plus team roster membership. The separate table is added when competition-specific multi-sport eligibility requires it.

### `team_membership`

| Column | Type | Notes |
|---|---|---|
| id | integer PK | |
| team_id | FK team | required |
| player_id | FK player | required |
| jersey_number | smallint | nullable |
| position | varchar(80) | |
| is_captain | boolean | default false |
| is_vice_captain | boolean | default false |
| joined_at | date | |
| left_at | date | nullable |
| is_active | boolean | default true |
| created_at, updated_at | timestamptz | |

Unique `(team_id, player_id)`. The service enforces one active membership per player per team. Captain and vice-captain are stored on the membership, not on the team, so the roster is the single source of truth.

### `pair`

Badminton doubles pair profile, reusable or temporary.

- Phase 3: id, name, player_a_id FK player, player_b_id FK player, status, is_active, created_at, updated_at.
- Check `player_a_id <> player_b_id`.
- Phase 4 adds `tournament_id` and the tournament entry relationship. The current pair profile is intentionally reusable across competitions.

## 4. Competition

### `ruleset`

| Column | Type | Notes |
|---|---|---|
| id | integer PK | |
| sport_id | FK sport | required |
| name | varchar(120) | required |
| version | integer | required |
| config | jsonb | validated by sport schema |
| is_default | boolean | default false, one default per sport |
| created_by_id | FK user | nullable |
| created_at, updated_at | timestamptz | |

Unique `(sport_id, name, version)`. Tournaments select a ruleset; every match stores a full `ruleset_snapshot` so completed matches keep their rules.

### `tournament`

This is the competition entity. A separate `competition` table is intentionally not created; the conceptual list allows avoiding duplicate tables.

| Column | Type | Notes |
|---|---|---|
| id | integer PK | |
| name | varchar(180) | required |
| slug | varchar(200) | unique |
| description | text | |
| sport_id | FK sport | required |
| category_id | FK sport_category | required |
| organization_id | FK organization | nullable |
| organizer_id | FK user | required |
| location_id | FK location | required |
| venue_id | FK venue | nullable |
| start_date, end_date | date | required |
| registration_deadline | date | nullable |
| registration_fee | numeric(10,2) | nullable |
| prize_info | text | |
| image_path | varchar(255) | |
| ruleset_id | FK ruleset | required |
| status | varchar(32) | draft, registration_open, registration_closed, upcoming, ongoing, completed, cancelled |
| format | varchar(32) | knockout, round_robin, league, group_knockout |
| max_entries | integer | nullable |
| tiebreak_config | jsonb | ordered tiebreak keys |
| created_at, updated_at | timestamptz | |

Indexes: `sport_id`, `status`, `start_date`, `location_id`, `(sport_id, status)`.

### `tournament_staff`

- id, tournament_id, user_id, role (`organizer`, `manager`, `scorer`, `referee`), unique `(tournament_id, user_id, role)`.

### `tournament_entry`

| Column | Type | Notes |
|---|---|---|
| id | integer PK | |
| tournament_id | FK tournament | required in Phase 4; ad-hoc entries arrive with casual matches |
| entry_type | varchar(16) | team, player, pair |
| team_id, player_id, pair_id | FK nullable | exactly one set |
| display_name | varchar(200) | snapshot for display |
| seed | integer | nullable |
| status | varchar(24) | pending, approved, rejected, withdrawn, eliminated |
| registered_by_id | FK user | nullable |
| notes | text | |
| created_at, updated_at | timestamptz | |

Check constraint: exactly one participant column is non-null. Partial unique indexes for tournament entries.

### `tournament_squad_member` (deferred)

- Planned for competition-specific eligibility: id, entry_id FK tournament_entry (team entry), player_id FK player, jersey_number, position, is_captain, is_active; unique `(entry_id, player_id)`.
- Phase 4 uses the team roster as the eligibility source. The separate squad table is added when tournament-specific squad locks are required.

## 5. Matches

### `match`

A fixture and a live match are the same row. The status tells the story.

| Column | Type | Notes |
|---|---|---|
| id | integer PK | |
| slug | varchar(220) | unique public URL |
| tournament_id | FK tournament | nullable for casual matches |
| sport_id | FK sport | required |
| category_id | FK sport_category | nullable |
| venue_id | FK venue | nullable |
| scheduled_at | timestamptz | required |
| started_at, ended_at | timestamptz | nullable |
| status | varchar(24) | scheduled, ready, live, paused, interval, completed, postponed, cancelled, abandoned, forfeited |
| round_name, group_name, stage | varchar(80) | fixture metadata |
| bracket_position | integer | nullable |
| ruleset_id | FK ruleset | nullable |
| ruleset_snapshot | jsonb | required before start |
| version | integer | default 1, optimistic concurrency |
| score_summary | jsonb | denormalized public score card |
| result_summary | text | |
| winner_side | char(1) | A, B, or null |
| scorer_id | FK user | primary scorer |
| created_by_id | FK user | |
| is_featured | boolean | default false |
| created_at, updated_at | timestamptz | |

Indexes: `status`, `sport_id`, `tournament_id`, `venue_id`, `scheduled_at`, `(sport_id, status, scheduled_at)`, `slug`.

### `match_side`

| Column | Type | Notes |
|---|---|---|
| id | integer PK | |
| match_id | FK match | required |
| side | char(1) | A or B |
| entry_id | FK tournament_entry | nullable for a TBD knockout slot |
| source_match_id | FK match | nullable; winner of an earlier match |
| source_side | char(1) | nullable; specific side or null for the winner |
| display_name_snapshot | varchar(200) | |
| score | integer | nullable primary score |
| score_detail | jsonb | sport-specific display data |
| is_home | boolean | default false |

Unique `(match_id, side)`, unique `(match_id, entry_id)` (nulls allowed). Knockout brackets link later rounds through `source_match_id`; the organizer resolves placeholders through the match edit form.

### `match_official`

- id, match_id, user_id, role (`referee`, `umpire`, `scorer`, `assistant`), unique `(match_id, user_id, role)`.

### `match_scoring_device`

- id, match_id, device_uuid varchar(64), user_id, is_primary, registered_at, last_seen_at, revoked_at.
- Unique `(match_id, device_uuid)`.
- Only one active primary device per match, enforced by a partial unique index.

### `match_event`

| Column | Type | Notes |
|---|---|---|
| id | bigint PK | |
| match_id | FK match | required |
| seq | integer | required, unique per match |
| client_uuid | varchar(64) | required, unique per match |
| event_type | varchar(64) | required |
| payload | jsonb | validated per type |
| actor_id | FK user | required |
| match_version | integer | version after applying |
| created_at | timestamptz | |
| voided_at | timestamptz | nullable |
| voided_by_id | FK user | nullable |
| correction_of_id | FK match_event | nullable |
| reason | text | nullable |

Unique `(match_id, client_uuid)`, unique `(match_id, seq)`. Index `(match_id, created_at)`, `(match_id, event_type)`.

`match_event` is the canonical audit and synchronization record. The typed football and cricket projections are derived from it. Undo creates a new event with `correction_of_id`, marks the target `voided_at`, and sets the projection's `is_void` flag; nothing is deleted.

### `match_correction`

- id, match_id, original_event_id, correction_event_id, corrected_by_id, reason, old_payload jsonb, new_payload jsonb, created_at.

### `audit_log`

- id, user_id nullable, action, entity_type, entity_id, before_data jsonb, after_data jsonb, ip, user_agent, created_at.
- Index `(entity_type, entity_id)`, `created_at`.
- The acting user is loaded with a joined relationship for the audit list.

## 6. Football

### `football_match_state`

One row per match.

- match_id PK/FK, period, period_length_seconds, period_base_seconds, clock_started_at, accumulated_seconds, is_clock_running, stoppage_seconds, score_a, score_b, shootout_a, shootout_b, status, last_event_seq, updated_at.
- `period_base_seconds` is the total match time at the start of the current period; the display clock is elapsed time minus this base.

### `football_lineup`

- id, match_id, side, player_id, is_starter, is_captain, is_goalkeeper, jersey_number, position.
- Unique `(match_id, player_id)`.

### `football_event`

- id, match_id, event_id FK match_event unique, side, player_id nullable, related_player_id nullable, event_type, minute, period, added_time, notes, is_void, created_at.
- Types: goal, own_goal, penalty_goal, missed_penalty, yellow_card, red_card, substitution, injury, period_start, period_end, shootout_goal, shootout_miss.

## 7. Cricket

### `cricket_match_state`

- match_id PK/FK, current_innings_id nullable FK, innings_number, target nullable, toss_winner_side, toss_decision, status, last_event_seq, updated_at.

### `cricket_innings`

- id, match_id, innings_number, batting_side, bowling_side, opening_striker_id, opening_non_striker_id, opening_bowler_id, target nullable, status, max_overs, max_wickets, balls_per_over, runs, wickets, legal_balls, wides, no_balls, byes, leg_byes, penalty_runs, started_at, ended_at.
- Unique `(match_id, innings_number)`.

### `cricket_lineup`

- id, match_id, side, player_id, batting_order, is_captain, is_wicketkeeper.
- Unique `(match_id, player_id)`.

### `cricket_delivery`

| Column | Type | Notes |
|---|---|---|
| id | bigint PK | |
| match_id | FK match | |
| innings_id | FK cricket_innings | |
| event_id | FK match_event | unique |
| over_number | integer | 1-based |
| ball_in_over | integer | next legal ball number, 1..balls_per_over |
| batter_id, non_striker_id, bowler_id | FK player | nullable on player deletion |
| new_batter_id | FK player | nullable, incoming batter after a wicket |
| runs_batter | integer | default 0 |
| extras_type | varchar(16) | wide, no_ball, bye, leg_bye, penalty, null |
| extras_runs | integer | default 0 |
| is_legal_ball | boolean | false for wide/no-ball/penalty |
| is_wicket | boolean | default false |
| is_void | boolean | default false |
| created_at | timestamptz | |

Indexes: `(match_id)`, `(innings_id)`.

### `cricket_wicket`

- id, match_id, innings_id, delivery_id nullable unique, dismissed_player_id nullable, wicket_type, bowler_id nullable, fielder_id nullable, batter_runs_at_dismissal, team_runs_at_dismissal, is_void, created_at.
- Bowler credit is stored explicitly because run outs and retired dismissals are not credited to the bowler.

Batting and bowling scorecards are derived from non-voided deliveries and wickets. Per-match totals are computed by replaying the deliveries in the service layer and cached through ETags; career aggregates use indexed queries. If measurements show a need, per-match materialized stat tables can be added without changing the event source.

## 8. Badminton

### `badminton_match_state`

- match_id PK/FK, current_game_number, games_a, games_b, serving_side, server_player_id, receiver_player_id, first_server_side, first_server_player_id, first_receiver_player_id, interval_state, change_ends_state, game_break, status, last_event_seq, updated_at.
- The first-server fields are the immutable setup used to replay service courts deterministically.

### `badminton_game`

- id, match_id, game_number, points_a, points_b, winner_side, status, started_at, ended_at.
- Unique `(match_id, game_number)`.
- The next game row is created only when the scorer starts the next game.

### `badminton_rally`

- id, match_id, game_id, event_id FK match_event unique, rally_number, scoring_side, server_side, server_player_id, receiver_player_id, points_a_after, points_b_after, is_void, created_at.
- Index `(match_id)`, `(game_id)`.

Service courts, server, and receiver are derived by replaying the rally and game-start events. The typed rally projection is for scorecards and recent-rally lists; the canonical source is `match_event`.

## 9. Platform

### `application_setting`

- id, key varchar(120) unique, value jsonb, updated_by_id, updated_at.

### `notification`

- id, user_id, type, title, body, read_at, created_at.

### `synchronization_log`

- id, match_id, device_uuid, client_uuid, status, request_payload jsonb, response_payload jsonb, error, created_at.
- Index `(match_id, created_at)`, `(client_uuid)`.

## 10. Derived data

The following are derived, not independently edited:

- Match score summaries and side score details.
- Football score, shootout score, and clock display.
- Cricket innings totals, batting cards, bowling cards, fall of wickets, partnerships, run rates, and required runs.
- Badminton game scores, games won, serving side, and match result.
- Tournament standings.
- Player and team career statistics.

Derived values are recalculated from events, deliveries, rallies, and completed matches. A cached summary must be reproducible from the source rows; if it cannot be, it is a bug.

## 11. Index plan

Indexes are added for actual query patterns:

- Public live list: `match (status, sport_id, scheduled_at)`.
- Tournament fixtures: `match (tournament_id, scheduled_at)`.
- Venue schedule: `match (venue_id, scheduled_at)`.
- Match event sync: unique `(match_id, client_uuid)`, unique `(match_id, seq)`.
- Cricket scorecard: `cricket_delivery (innings_id, over_number, ball_in_over)`.
- Badminton timeline: `badminton_rally (match_id, game_id, rally_number)`.
- Team and player lookups: unique slugs, `team_membership (player_id)`, `tournament_entry (tournament_id, status)`.
- Audit review: `audit_log (entity_type, entity_id, created_at)`.

No index is added without a query that uses it. Composite indexes are reviewed during the performance phase.

## 12. Migration strategy

- Alembic from the first commit.
- One migration per logical schema change.
- CI upgrades a fresh PostgreSQL database and verifies the current revision.
- Tests use `db.create_all()` for speed and a separate migration test verifies a fresh upgrade.
- Destructive changes use expand-and-contract: add, backfill, switch reads, then remove in a later migration.
- Seed data is idempotent and separate from migrations.

## 13. Intentional simplifications

| Conceptual entity | Implementation |
|---|---|
| `Competition` | `Tournament` is the competition entity; categories are `SportCategory` |
| `Fixture` | `Match` with a scheduled status; no duplicate fixture table |
| `MatchSide` | One row per side, referencing a `TournamentEntry` |
| `CricketWicket` | Explicit table for bowler attribution and non-delivery dismissals |
| `CricketBattingStatistics`, `CricketBowlingStatistics` | Derived from deliveries and wickets; materialize later only if measured |
| `MatchAuditLog` | Generic `AuditLog` filtered by `entity_type = 'match'` |
| `MatchScorer` | `Match.scorer_id` plus `match_official` for additional officials |

These choices keep the schema normalized without duplicating the same score in unrelated tables.
