# GramScore

Community sports live scoring and tournament management for local football, cricket, and badminton.

GramScore lets organizers run village and neighborhood competitions, lets scorers record matches from a phone, and lets anyone follow live scores without an account.

![A live football match as spectators see it](docs/images/live-match.png)

## What it does

- **Public score pages, no account needed:** live scores, results, fixtures, standings, lineups, football timelines, cricket scorecards and badminton games. Open pages update by themselves, every 5 seconds during a match.
- **Scoring screens for phones** in football, cricket and badminton, with undo and a full event history.
- **Keeps scoring when the connection drops:** actions wait on the phone and are sent in order when it returns, and nothing is counted twice. In cricket only one ball can wait, because the next ball depends on the server's answer. The scoring page must already be open; it cannot be opened without a connection.
- **Tournaments:** knockout, round robin, league, and groups followed by knockout. Winners move into the next round when a result comes in, and out again if it is undone.
- **Local rules:** overs, players, points and match length are set per tournament and saved with each match.
- **Bangla first,** with English as the second language.
- **Roles:** administrators run tournaments; scorers see only the matches they were given.

Not built yet: public player and team pages. [`docs/DEVELOPMENT_LOG.md`](docs/DEVELOPMENT_LOG.md) has the history.

## How it fits together

```mermaid
flowchart TD
    S[Scorer's phone] --> Q[Queue on the phone]
    Q -->|in order, each once| F[Flask]
    F --> E[Match events]
    E --> R[Score, clock, standings]
    R --> K[Winner moves to the next round]
    E --> DB[(PostgreSQL)]
    R --> DB
    A[Administrator] -->|teams, fixtures, rules| F
    DB --> P[Public score pages]
    V[Spectator, no account] -->|asks again every 5 seconds| P
```

## Try it with demo data

After the installation below:

```powershell
flask seed-demo --password choose-a-password
```

This adds three tournaments with finished, live and coming matches. Sign in as `demo_scorer` with that password to score. Without `--password`, nobody can sign in to the demo account. All teams and people are invented.

## Technology stack

- Python 3.12, Flask application factory, blueprints.
- Flask-SQLAlchemy, SQLAlchemy 2.x, Flask-Migrate/Alembic.
- PostgreSQL 17 for development, tests, and CI. SQLite is available only as an optional convenience.
- Jinja2, HTML5, a small custom CSS design system, and vanilla JavaScript.
- Pytest, Playwright, and Locust for tests and performance checks.
- Docker Compose for the local PostgreSQL service.

## Local installation

Requirements: Python 3.12, Docker Desktop (for PostgreSQL), and Git.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
Copy-Item .env.example .env
docker compose up -d db
flask db upgrade
flask run
```

Open http://127.0.0.1:5000.

PostgreSQL is exposed on host port **5433** by default so it does not clash with a local PostgreSQL installation on 5432.

## Environment configuration

Copy `.env.example` to `.env` and change values for your machine. Never commit `.env`.

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | Flask session and CSRF signing key. Use a long random value. |
| `DATABASE_URL` | SQLAlchemy database URL. Defaults to local PostgreSQL. |
| `TEST_DATABASE_URL` | Database used by the test suite. |
| `APP_NAME` | Configurable product name. |
| `DEFAULT_LOCALE` | `bn` or `en`. |
| `APP_TIMEZONE` | Display timezone, default `Asia/Dhaka`. |

## Database and migrations

```powershell
docker compose up -d db
flask db upgrade
flask db migrate -m "describe change"
flask db upgrade
```

Tests use a separate `gramscore_test` database. The test fixture creates it if it does not exist, using the credentials in `TEST_DATABASE_URL`.

## First administrator

Create the built-in roles and the first super administrator:

```powershell
flask seed-roles
flask seed-sports
flask create-admin
```

`create-admin` prompts for a username, email, full name, and password. Sign in at `/auth/login`; the administration portal is at `/admin/`.

The community directory includes locations, venues, sports and categories, teams, player profiles, rosters, and badminton pairs. Run `flask seed-sports` once to create the three scoring sports, their default categories, and rulesets.

## Tournament workflow

1. Create a tournament and choose its sport, category, ruleset, location, dates, and format.
2. Add approved entries: teams, individual players, or badminton pairs.
3. Generate fixtures for round robin/league, knockout, or group stage plus knockout, or add a fixture manually.
4. Edit kick-off times, venues, scorers, officials, and knockout placeholders.
5. Standings are derived from completed matches; no standings are hardcoded.

## Scoring a football match

1. Open the match from **My matches**, or go to `/scorer/matches/<match_id>`.
2. Confirm both lineups first, including starters, substitutes, captain, and goalkeeper.
3. Start the clock, record goals, own goals, penalties, cards, substitutions, injuries, shootout kicks, and stoppage time.
4. Undo an accidental goal, card, or substitution from the event history. Clock events require an administrative correction.
5. Finish with **Full time**. The result, player statistics, and tournament standings update from the event log.

Every scoring action is stored with a sequence, client UUID, actor, and match version. Replayed requests are idempotent, and stale versions return a conflict instead of overwriting the server.

Only a super administrator can create or edit staff accounts. Administrators can view the dashboard and audit log.

## Scoring a cricket match

1. Open the match from **My matches**, or go to `/scorer/cricket/matches/<match_id>`.
2. Confirm both XIs, the toss, and the opening batters and bowler.
3. Record each delivery with the 0–6 run buttons, extras, and wicket fields. The console prompts for a new bowler after every over.
4. Undo the last delivery with a reason if the score is wrong.
5. The first innings ends on all out, overs complete, or target reached. Set the second-innings openers and continue to the result.

Wides, no-balls, and penalty runs do not count as legal balls; byes and leg byes do. The scorecard, extras, fall of wickets, run rates, and result are derived from the delivery log.

## Scoring a badminton match

1. Open the match from **My matches**, or go to `/scorer/badminton/matches/<match_id>`.
2. Confirm the first serving side, first server, and first receiver.
3. Tap the side that wins each rally. The console tracks points, service, server, receiver, and service courts.
4. At a game break, start the next game. The previous game's winner serves first.
5. The match ends when a side wins the majority of the configured games.

## Development server

```powershell
flask run
```

The Flask development server is used for local development only. This build is intentionally local-only; production deployment artifacts are out of scope by project decision.

## Tests

```powershell
pytest
pytest --cov=app --cov-report=term-missing
```

CI runs linting, the test suite, and a fresh database migration on every push and pull request.

## Git workflow

- `main` holds stable releases.
- `develop` integrates completed feature work.
- Work happens on short-lived `feature/*` branches.
- Feature branches are pushed, opened as pull requests into `develop`, and merged after checks pass.
- Releases move from `develop` to `main` through a release pull request.

## Documentation

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
- [`docs/DATABASE_DESIGN.md`](docs/DATABASE_DESIGN.md)
- [`docs/SCORING_RULES.md`](docs/SCORING_RULES.md)
- [`docs/FOOTBALL_SCORING.md`](docs/FOOTBALL_SCORING.md)
- [`docs/CRICKET_SCORING.md`](docs/CRICKET_SCORING.md)
- [`docs/BADMINTON_SCORING.md`](docs/BADMINTON_SCORING.md)
- [`docs/API_DOCUMENTATION.md`](docs/API_DOCUMENTATION.md)
- [`docs/DEVELOPMENT_LOG.md`](docs/DEVELOPMENT_LOG.md)

Additional sport, offline, security, and performance documents are added as their phases land.

## Fonts

The interface uses **Hind Siliguri**, bundled locally under the SIL Open Font License. The license text is at [`app/static/fonts/hind-siliguri/OFL.txt`](app/static/fonts/hind-siliguri/OFL.txt). Bundling the font avoids a network request and keeps Bengali typography consistent offline.

## Known limitations

- This build is local-only. There is no production deployment, HTTPS setup, reverse proxy, or backup automation.
- Email delivery is not configured, so there is no email verification or self-service password reset in the first release.
- Bengali interface strings are maintained in the repository; native-speaker review is recommended before a public launch.
- Performance figures are measured on the development machine and are not production claims.

## Licence

[MIT](LICENSE). The Hind Siliguri font has its own licence, the SIL Open Font License.
