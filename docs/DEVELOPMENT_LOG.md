# Development Log

## 2026-12-10 — Phase 1: Project foundation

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
- BWF Laws of Badminton and the approved 3×15 system, effective 4 January 2027, with 3×21 retained as an alternate.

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
