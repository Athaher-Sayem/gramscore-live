# Security

## Scope

GramScore is currently a local-only build. This document records the controls that are implemented and the controls that are still missing. It does not claim production readiness.

## Implemented controls

### Authentication

- Passwords are hashed with Werkzeug's current default (scrypt), never stored in plain text.
- Login accepts a username or email address; both are normalized to lowercase before lookup.
- Failed logins return one generic message and do not reveal whether an account exists.
- Inactive accounts cannot sign in.
- An active session is invalidated on the next request if the account becomes inactive.
- The session is cleared before login to rotate session data, then the locale preference is restored.
- Session cookies are HTTP-only and SameSite=Lax. Secure cookies and HSTS are enabled when `SESSION_COOKIE_SECURE` is on.
- Login POST requests are rate-limited to 10 per minute per client.
- CSRF protection is enabled through Flask-WTF. State-changing forms include a token.
- The development server is local-only. HTTPS is not configured in this build.

### Authorization

- Global roles: super admin, admin, organizer, team manager, scorer, referee.
- `User.is_superadmin` is the only global bypass.
- Only super administrators can list, create, edit, activate, or deactivate staff accounts.
- Administrators can view the dashboard and audit log but cannot manage users.
- Team managers and scorers will receive scoped tournament and match permissions in later phases; a global role alone will not grant access to another organizer's matches.
- Authorization is enforced on the server. Hiding a button is not treated as a security control.

### Scoring authorization

- A football match can be scored by its assigned scorer, a tournament staff member with the scorer role, or an administrator.
- The scorer API returns `401` for an unauthenticated session and `403` for an unassigned user.
- Every scoring event records the actor, client UUID, sequence, event type, payload, and match version.
- The server validates the event type, side, player lineup membership, and expected version. It never accepts a browser-supplied total score.
- Undo is a compensating event. The original event and its typed projection remain in the audit history, with the correcting user and reason.
- Clock events cannot be undone from the scorer console; they require an administrative correction.

### Audit logging

- User creation, updates, activation, deactivation, login, and logout write an `audit_log` row.
- Audit rows include the actor, action, entity, before/after snapshots for user changes, IP address, user agent, and UTC timestamp.
- Password hashes are excluded from audit snapshots.
- The audit list is paginated and filterable by action and entity.

### Input and output

- WTForms validates usernames, emails, lengths, roles, and passwords.
- SQLAlchemy parameterizes database queries.
- Jinja2 autoescaping is enabled by default.
- A strict Content Security Policy limits scripts, styles, images, and connections to the same origin.
- Security headers include `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, and a restrictive `Permissions-Policy`.
- Private player and user contact fields are not exposed by public serializers; public player pages arrive in Phase 8.

### Secrets

- `.env` is ignored by Git.
- `.env.example` contains placeholders only.
- Production configuration refuses to start with a placeholder `SECRET_KEY`.
- No credentials are committed to the repository.

## Known gaps

- No email verification, password reset, or multi-factor authentication.
- Rate limiting uses in-memory storage, which is per-process. A shared store is needed if the app is ever run with multiple workers.
- Account administration writes `audit_log` rows. Scoring uses the append-only `match_event` history with actor, reason, correction link, and voided targets.
- Offline scoring and multi-device conflict reconciliation are not implemented yet; those controls belong to Phase 9.
- No dependency vulnerability scan or container scan yet; these belong to Phase 10.
- No production HTTPS, reverse proxy, or secure backup process because deployment is out of scope for this build.
- Upload validation is not implemented yet; team, player, and tournament images arrive in Phase 3.

## Security review checklist for later phases

- [ ] Add file upload validation and re-encoding.
- [ ] Add scoped tournament and match permission tests.
- [ ] Add scoring correction audit rows and permission checks.
- [ ] Add API authentication and CSRF strategy for offline sync.
- [ ] Add dependency and secret scanning to CI.
- [ ] Add rate limits to registration and public write endpoints.
- [ ] Review the CSP after adding any new frontend behavior.
- [ ] Add session expiry and remember-me review.
- [ ] Add a responsible disclosure contact before any public launch.
