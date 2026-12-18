# Requirements traceability

| Requirement | Implementation | Evidence |
|---|---|---|
| Registration, login, logout, sessions | `identity.py` | `test_phase2.py`, e2e `workflow.spec.ts` |
| Firm creation, roles, membership by email, assignments | `tenancy.py`, `policies.py`, Firm dashboard | `test_phase2.py`, `test_security.py` |
| PDF/PNG/JPEG batch upload, ≥ 50 PDFs per workspace | `documents.py`, `uploads.py` | `test_phase3.py` (50 distinct PDFs), E28 |
| Exact-content deduplication, concurrent safety | `UNIQUE(firm_id,workspace_id,sha256)` | `test_phase3.py`, E11–E13 |
| Asynchronous, restart-safe processing with retries | `worker.py` | `test_answering.py` (transient retry, crashed lease), E15–E16 |
| Native text, tables, OCR, rotation, vision for handwriting | `worker.py` | E02–E04, `test_rotated_scan_is_straightened` |
| Structured invoice fields with evidence; no silent correction; null not zero | `structured.py` | `test_extraction.py`, E01, E06–E08, E27 |
| Hybrid retrieval with tenant filtering before ranking | `retrieval.py`, `search.py` | `test_answering.py`, E05, E21–E23, retrieval-evaluation.md |
| Evidence-backed answers, citation validation, no-answer, conflicts | `answering.py` | `test_answering.py`, E09–E10, E25–E26 |
| Atomic visibility of new generations | publish transaction + `published_generation` filter | E17–E18 |
| Cache correctness | `cache.py` keyed by `index_version` | `test_local_features.py`, `test_generated_answer_is_scoped...`, E19–E20 |
| Untrusted document content | passage wrapping + validation | `test_passages_are_marked_as_untrusted_data`, E25 |
| Frontend: all six screens | `frontend/src/screens/*` | e2e test + screenshots |
| Security headers, rate limiting, stale permissions | `main.py`, `search.py` | `test_security.py` |
| Docker, CI | `Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml` | CI pipeline |
| Documentation | `README.md`, `HLD/`, `LLD/`, `evaluation/` | this directory |
