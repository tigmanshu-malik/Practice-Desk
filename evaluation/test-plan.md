# Test plan

| Layer | Tool | Location | How to run |
|---|---|---|---|
| Unit + API integration (SQLite) | pytest | `backend/tests` | `cd backend && SECRET_KEY=$(python -c "import secrets;print(secrets.token_hex(32))") DATABASE_URL=sqlite:///test.db REDIS_URL=redis://localhost:6379/15 python -m pytest -q` |
| Same suite on PostgreSQL | pytest | `backend/tests` | add `PRACTICE_TEST_DATABASE_URL=postgresql+psycopg://user:pw@host:5432/practice_desk_test` |
| Browser end-to-end | Playwright | `frontend/e2e/workflow.spec.ts` | API + worker running, then `cd frontend && npx playwright test` |
| Evaluation matrix E01–E28 | script | `evaluation/run_evaluation.py` | against a seeded deployment with fixtures loaded |
| Retrieval quality and latency | script | `evaluation/retrieval_and_performance.py` | same |

Test files: `test_health.py` (liveness), `test_phase2.py` (identity, tenancy), `test_phase3.py` (upload, dedup, quotas, 50 PDFs), `test_worker.py` / `test_local_features.py` (processing, history, cache), `test_extraction.py` (structured rules), `test_answering.py` (retrieval, validation, provider failures, retries, rotation), `test_security.py` (new endpoints, stale permissions, injection strings, headers, rate limit).

The AI layer is exercised with a scripted provider so that validation logic is tested deterministically; the live Gemini path is exercised by the evaluation scripts.
