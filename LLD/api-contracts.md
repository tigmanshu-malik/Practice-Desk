# API contracts

All routes are under `/api/v1` except `/health`. Interactive documentation: `/docs` (OpenAPI at `/openapi.json`). Errors are `{"detail": "..."}`.

## Identity
| Method | Path | Body / result |
|---|---|---|
| POST | /auth/register | `{email, password≥12}` → 201 `{id,email}`; 409 if taken |
| POST | /auth/login | → `{access_token, token_type, expires_in}` + refresh cookie; 401/429 |
| POST | /auth/refresh | header `X-Practice-Session: 1` → new access token, rotated cookie |
| POST | /auth/logout | header `X-Practice-Session: 1` → 204 |
| GET | /auth/me | `{id,email}` |

## Firms and workspaces
| Method | Path | Notes |
|---|---|---|
| POST/GET | /firms | create (caller becomes owner) / list own firms with role |
| GET | /firms/{fid}/members | admin+ |
| POST | /firms/{fid}/members | admin+, `{email, role}` for an already registered user |
| PUT/DELETE | /firms/{fid}/members/{uid} | admin+, change role / remove (role change clears assignments) |
| POST/GET | /firms/{fid}/workspaces | create (admin+) / list visible |
| GET | /workspaces/{wid} | workspace with caller's role |
| GET | /firms/{fid}/workspaces/{wid}/members | admin+ |
| PUT/DELETE | /firms/{fid}/workspaces/{wid}/members/{uid} | assign / unassign accountant or client |

## Documents
| Method | Path | Notes |
|---|---|---|
| POST | /workspaces/{wid}/documents | multipart `files` (≤10 per request) → 202 `{items:[{document_id, job_id, status, duplicate}]}` |
| GET | /workspaces/{wid}/documents | list with latest job `job_stage`, `job_attempts`, `job_error_code`, `job_error_message` |
| GET | /documents/{did} · /status | metadata · status + latest job |
| GET | /documents/{did}/original | private original bytes |
| GET | /documents/{did}/pages/{n}/image | PNG render of a page (citation permission) |
| POST | /documents/{did}/retry | failed only → new generation |
| GET | /documents/{did}/extraction · /export | published snapshot (pages, structured, warnings, index) |

## Questions
`POST /workspaces/{wid}/chat` with `{question, document_ids?}` returns:
```json
{"answer": "...", "answer_status": "answered|partial|conflict|not_found|evidence_only",
 "claims": [{"text": "...", "citations": [{"document_id","filename","page_number","chunk_id","quote","supporting_text"}]}],
 "citations": [...], "conflicts": [{"description","citations"}], "limitations": ["..."],
 "retrieval": [{"chunk_id","score","lexical","semantic"}], "index_version": 7,
 "retrieval_metadata": {"cache_hit": false, "duration_ms": 41.2, "provider": "gemini", "candidate_chunks": 312}}
```
`GET /workspaces/{wid}/history` (own last 50) and `GET /documents/{did}/citations/{page}` (page text).
