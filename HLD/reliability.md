# Reliability

| Failure | Behaviour |
|---|---|
| Worker crash mid-job | Job stays `processing` with a 30-minute lease; another worker reclaims it after expiry (max 3 attempts) |
| Gemini 429/5xx/timeouts | Up to 3 HTTP retries with backoff; if still failing, the job is requeued with delay (20 s × attempt) and the UI shows "retrying automatically" |
| Gemini permanent error during embedding | Document is still published with keyword search only and a visible warning |
| Gemini unavailable while answering | Response is `evidence_only` with the ranked passages and a limitation note |
| Damaged or unsupported file | Rejected at upload with 415/422 and a specific message; batch is atomic |
| Extraction error | Job and document marked `failed` with a human-readable reason and an authorised Retry button (new generation) |
| Redis down | Cache falls back to an in-process LRU; correctness unaffected |
| Duplicate result from a slow worker | Publish checks the attempt number under a row lock and discards stale results |
| Partial publish | Impossible: pages, chunks, snapshot, status and `index_version` change in one transaction |

Health: `/health` (liveness) and `/api/v1/health/dependencies` (database + Redis).
