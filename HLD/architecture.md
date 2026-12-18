# Architecture

Practice Desk is a **modular monolith** with one separately scaled worker process.

| Component | Technology | Responsibility |
|---|---|---|
| Web app | React 19 + TypeScript + Vite, served by the API at `/app/` | All screens; holds the access token in memory only |
| API | FastAPI (Python 3.12) | Auth, tenancy, upload validation, authorization, retrieval, answering |
| Worker | Same image, `python -m app.worker` | Extraction, OCR, vision transcription, embeddings, atomic publish |
| Database | PostgreSQL 16 (SQLite for isolated tests) | Source of truth: tenants, originals (BYTEA), jobs, pages, chunks, embeddings, snapshots, history, audit |
| Cache | Redis 7 (in-process LRU fallback) | Answer cache only; never decides readiness or authorization |
| AI provider | Google Gemini via REST behind `app/ai.py` | Embeddings (`gemini-embedding-001`, 768 dims), grounded JSON answers and page transcription (`gemini-2.5-flash`) |
| OCR | Tesseract 5 | Orientation detection and first-pass OCR |

## Module map (backend/app)
| Module | Role |
|---|---|
| `identity.py` | Registration, Argon2id passwords, JWT access tokens, rotating refresh cookie, login throttling |
| `tenancy.py`, `policies.py` | Firms, memberships, workspaces, assignments; the single authorization query used everywhere |
| `documents.py`, `uploads.py`, `originals.py`, `rendering.py` | Batch upload, file inspection, private originals, status/retry/extraction/export, page rendering |
| `worker.py`, `structured.py` | Job claiming with leases, extraction pipeline, structured fields, reconciliation, chunking, publish |
| `ai.py` | Provider abstraction: `GeminiProvider` and `OfflineProvider` |
| `retrieval.py`, `answering.py`, `search.py`, `cache.py` | Hybrid retrieval, grounded answers with validation, chat/history/citation APIs, cache |

## Key decisions and deviations from the recommended stack
| Recommended | Used | Why |
|---|---|---|
| Celery + Redis broker | PostgreSQL job table + leases polled by the worker | One commit covers document, original and job; no broker state to lose; restart-safe. Same guarantees with fewer moving parts. |
| S3-compatible storage | BYTEA table behind `originals.py` | Originals share the transaction and backup of their metadata; the module boundary allows S3 later. |
| pgvector | Embeddings stored as JSON on the chunk row, cosine computed in the API after SQL authorization filtering | Keeps SQLite tests and Postgres identical; at ≤ 50 documents per workspace (a few thousand chunks) this takes milliseconds. pgvector is the documented scale-out path (see scalability.md). |
| Alembic | Ordered SQL migrations with an advisory lock (`app/db.py`) | Existing code base already used it; idempotent and transactional. |
| Tailwind / shadcn | Hand-written CSS (~150 lines) | Fewer dependencies; same professional layout. |

See `system-diagram.md` for data flow and `security-architecture.md` for isolation.
