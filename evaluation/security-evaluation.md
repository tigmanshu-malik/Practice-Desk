# Security evaluation

| Threat | Control | Test |
|---|---|---|
| Broken object-level authorization | Single policy query on every route, 404 for inaccessible | `test_phase2.py`, `test_phase3.py`, `test_security.py`, E21–E23 |
| Cross-tenant / cross-workspace leakage in search | SQL filter before ranking; composite FKs | `test_generated_answer_is_scoped_cited_and_cache_invalidated`, E21–E22 |
| Unauthorized downloads, exports, citations, page images | `document(..., action)` per route; clients limited to citations | `test_client_user_limits_and_page_images`, E23 |
| Unauthorized retries | `retry` action excludes clients; only failed jobs; budget of 3 | `test_phase3.py`, `test_security.py` |
| Stale membership | Membership checked per request, not in token | `test_stale_membership_loses_access_immediately` |
| Cache poisoning / cross-user cache | Key includes firm, workspace, user, role, index_version, models | `test_local_features.py`, E19–E20 |
| Prompt injection via documents | Passages marked untrusted; quote and number verification | `test_passages_are_marked_as_untrusted_data`, `test_fabricated_quote_and_unsupported_number_are_rejected`, E25 |
| Malicious uploads | Byte-signature detection, size/page/pixel limits, decompression-bomb limits | `test_phase3.py`, E14 |
| SQL injection | Parameterised queries only | `test_injection_strings_are_inert` |
| XSS | React escaping; CSP `script-src 'self'`; JSON API responses | `test_security_headers_and_rate_limit` |
| Excessive resource use | Upload limits, batch limit, 30 questions/min/user, login throttling | `test_security_headers_and_rate_limit`, `test_phase2.py` |
| Secret exposure | Keys only in env; `.env` git-ignored; Gemini key never sent to the browser | code review |
| Sensitive data in logs | Logs contain ids and exception classes, not document text | code review (`worker.py`) |

No known critical or high-severity issue is open. Residual risks are listed in `known-limitations.md`.
