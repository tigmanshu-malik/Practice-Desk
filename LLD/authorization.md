# Authorization and tenant access

The API supports an account belonging to several firms with different roles. Firm creation and the owner's membership commit together. Merely registering creates no memberships. An administrator adds an already-registered user by email (`POST /firms/{fid}/members`) or by account ID (`PUT /firms/{fid}/members/{uid}`). This flow works without an email service; unknown emails return the same 404 as an inaccessible firm. Never grant membership based on someone entering an email address at signup.

| Action | Owner | Admin | Accountant | Client |
| --- | --- | --- | --- | --- |
| List or open workspaces | All in firm | All in firm | Assigned | Assigned |
| Create workspaces, assign staff or clients | Yes | Yes | No | No |
| Manage admin membership | Yes | No | No | No |
| Remove or change the owner | No | No | No | No |
| Document review and export policy | All in firm | All in firm | Assigned | No |
| Chat and citation policy | All in firm | All in firm | Assigned | Assigned |

Document processing, bytes, search and chat routes arrive in subsequent phases. The policy for an existing document resolves both tenant keys from the database before authorizing a specific action. Child records inherit document ownership. A client user will upload and chat within assigned workspaces. The citation route must also validate a specific evidence anchor before returning source content.

## Try the API

Open `http://localhost:8000/docs` after the setup in the README. All paths below start with `/api/v1`.

1. Register using `POST /auth/register` and log in using `POST /auth/login`. Enter the access token in **Authorize**. Copy the account ID when adding another user.
2. Create a firm using `POST /firms` with `{"name":"North Practice"}`. Create a workspace using `POST /firms/{fid}/workspaces` with `{"name":"Juniper Transit"}`.
3. Add a second registered user using `PUT /firms/{fid}/members/{uid}` with `{"role":"accountant"}`. Assign them using `PUT /firms/{fid}/workspaces/{wid}/members/{uid}`.
4. In a separate browser profile, sign in as the accountant. `GET /firms/{fid}/workspaces` lists the assigned workspace. Removing the assignment takes effect with the same token. Use `DELETE` at either membership URL to revoke access.

The access token lasts up to 15 minutes. Each protected request checks the session, active account and current membership. Refresh rotates an opaque cookie, stored in the database as a SHA-256 digest. The session ends after seven days or logout. Same-origin clients call refresh and logout with the `X-Practice-Session: 1` header. The cookie is HttpOnly, SameSite Strict and Secure outside development and tests. Keep bearer tokens in memory. Login attempts use atomic database counters with a five-minute window per email and connection IP. Request handling ignores forwarded client IP headers for this counter. A reverse proxy deployment must configure trusted proxy handling before relying on client IP limits.

Role changes clear that user's workspace assignments. Removing firm membership cascades to the user's assignments in that firm. Administrative changes are audited in the same transaction. An unknown or inaccessible tenant resource returns 404. An authenticated member requesting a restricted action receives 403.

## Schema and verification

Run `python -m app.db` from the backend directory. Numbered SQL migrations execute in order, in a transaction. An advisory lock serializes PostgreSQL migration sessions. PostgreSQL is the primary database. SQLite with foreign keys enabled provides an isolated local test option. The document schema stores unpublished generations and nullable monetary values. Phase 6 will add the native vector index when the embedding provider and dimensions are selected.

The HTTP tests exercise registration, membership, assigned and unassigned clients, cross-firm reads, admin boundaries, rate limiting, cookie rotation, expiry and logout. Database tests exercise document access by action and composite foreign keys directly. The GitHub workflow uses a dedicated PostgreSQL 16 test database.

For sample identities and workspaces, run `python -m app.seed` once with `APP_ENV=development` (or `demo`). Set `DEMO_PASSWORD` to give every demo account the same known password; otherwise a random password per account is printed once. It creates Northbridge Accounting (owner, accountant assigned to Juniper Transit and Meridian Venue Works, client user assigned to Juniper Transit) and an isolated Southgate Partners firm. Running it again changes nothing.

## Enforcement points added after phase 2

| Route | Policy |
| --- | --- |
| `POST /workspaces/{wid}/chat` | Session, then workspace visibility, then each `document_ids` filter entry must be a document of that workspace. Chunks are filtered by firm, workspace, Ready status and published generation in SQL before any ranking. |
| `GET /documents/{did}/pages/{n}/image` | `citation` action (clients included, only for assigned workspaces). |
| `GET /documents/{did}/citations/{n}` | `citation` action, published generation only. |
| `GET /workspaces/{wid}/history` | Own questions in that workspace only. |
| `POST /firms/{fid}/members`, `GET /firms/{fid}/workspaces/{wid}/members` | Owner or administrator. |

Every check runs on every request against the database, so revoking an assignment or membership takes effect on the next request with the same token (see `tests/test_security.py::test_stale_membership_loses_access_immediately`).
