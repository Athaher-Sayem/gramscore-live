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

## 2026-12-10 — Phase 2: Authentication and administration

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
