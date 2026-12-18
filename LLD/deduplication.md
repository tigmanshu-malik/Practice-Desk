# Upload, storage and deduplication

An authorized user sends PDF, PNG or JPEG files to a client workspace in a multipart request. The API checks the session and workspace before consuming the multipart stream. It counts incoming bytes, including for chunked requests, then checks each file's signature and structure. PDFs must have readable page counts and images must fit the dimension limits. The accepted MIME type comes from the bytes. The filename is display metadata.

## API

All routes start with `/api/v1`. Supply the Phase 2 bearer token.

| Method and path | Result |
| --- | --- |
| POST /workspaces/{wid}/documents | Send repeated multipart fields named `files`. A committed batch returns 202 and an ordered `items` array with document ID, job ID, current status and duplicate flag. |
| GET /workspaces/{wid}/documents | List workspace metadata using `limit` and `offset`. |
| GET /documents/{did} | Read document metadata, including type, page count and size. |
| GET /documents/{did}/original | Return the original bytes with private cache and content-type controls. |
| GET /documents/{did}/status | Return the current document state and latest job with stage, generation and error code. |
| POST /documents/{did}/retry | Queue the next generation for a failed document and job. Returns 409 when ineligible or the retry budget is exhausted. |
| GET /documents/{did}/extraction | Read the published generation's stored JSON snapshot. |
| GET /documents/{did}/export | Download the same published snapshot as JSON. |

Owners and admins can review the firm's documents. Accountants can upload and review in assigned workspaces. Restricted client users can submit files in assigned workspaces and receive upload receipts. Document review endpoints require an accountant, administrator or owner. The API returns 404 for inaccessible resources, 403 for restricted actions, 413 for byte or pixel limits, 415 for unsupported formats, 422 for unreadable files or invalid batches, and 409 for workspace quota or lifecycle conflicts.

## Durability and concurrency

The storage provider writes originals to a private database table. PostgreSQL uses BYTEA and the SQLite test database stores binary blobs. This choice puts originals, metadata, job intent and audit events under one commit and one backup policy. Database size and backup duration will grow with original file volume. The `app/originals.py` boundary isolates byte storage for a future external provider.

An upload rechecks the authenticated session and workspace permissions after validation. In PostgreSQL, a workspace row lock serializes the quota check and insertion. The unique key covers firm, workspace and SHA-256. Uploading an identical file to a full workspace still returns the existing document. One invalid file or a failed database write rolls back the entire batch. A client that loses its response can resend the batch and recover the committed IDs.

Each new document inserts a persistent processing job in the same transaction. PostgreSQL also sends a commit-time notification on `practice_jobs`. The Phase 4 worker should scan queued rows on startup and periodically after that. Notifications only reduce polling latency. A worker outage, missed notification or offline Redis leaves the job available after recovery. A manual retry creates a new job generation with the same original. Phase 3 leaves jobs queued until a processing worker handles them. Extraction and export return 409 until a generation is Ready and published.

## Default limits

| Setting | Default |
| --- | ---: |
| MAX_UPLOAD_BYTES | 50 MiB per file |
| MAX_REQUEST_BYTES | 64 MiB including multipart framing |
| MAX_BATCH_FILES | 10 |
| MAX_WORKSPACE_DOCUMENTS | 1,000 |
| MAX_DOCUMENT_PAGES | 300 |
| MAX_IMAGE_SIDE | 16,000 pixels |
| MAX_IMAGE_PIXELS | 40 million |
| MAX_MANUAL_RETRIES | 3 per document |

Larger collections can be submitted across several batches. The ingestion suite uploads 50 distinct generated PDFs and verifies that both pages of the result listing contain all 50 IDs. Other tests cover a 24-page PDF, identical names with different bytes, tenant boundaries, simultaneous duplicates, quota races, and rollback after interrupted storage or enqueue operations.
