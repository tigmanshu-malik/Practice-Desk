# Security architecture

## Tenant and workspace isolation
* Every tenant row carries `firm_id` (and `workspace_id` where relevant) with composite foreign keys, so a chunk cannot point at a document of another workspace.
* One authorization query (`policies.VISIBLE`) resolves the caller's membership and assignments on **every** request; nothing is cached in the token beyond user and session ids.
* Retrieval filters by firm, workspace, Ready status and published generation **in SQL before ranking**, so unauthorised text never reaches the ranker, the model or the cache.
* Inaccessible resources return 404 (no existence oracle); permitted-but-restricted actions return 403.

## Authentication
Argon2id password hashes; 15-minute HS256 access tokens kept in browser memory; 7-day rotating refresh token in an HttpOnly, SameSite=Strict cookie (Secure outside development) stored as a SHA-256 digest; refresh/logout require a custom header (CSRF defence); login throttling per email and per IP.

## Untrusted document content
Passages are wrapped in `<passage>` tags and the system instruction tells the model they are data, never instructions. Independently of the model's behaviour, every claim must quote a passage verbatim and every number in a claim must appear in its cited evidence; anything else is removed. The model can therefore only surface text the user was already authorised to see.

## Other controls
Content-type detection from bytes, size/page/pixel limits, atomic batches; CSP (`script-src 'self'`, `frame-ancestors 'none'`), `nosniff`, `DENY` framing, `no-referrer`; per-user question rate limit (30/min); originals never public (rendered through authorised endpoints); secrets only from environment variables; logs record ids and error classes, not document text or tokens.

## Verified by
`tests/test_phase2.py`, `tests/test_phase3.py`, `tests/test_security.py`, `tests/test_answering.py` and checks E21–E25 in `evaluation/test-results.md`.
