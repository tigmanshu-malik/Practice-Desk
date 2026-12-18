# Database schema

Migrations: `backend/migrations/00N_*.sql`, applied in order by `python -m app.db` inside one transaction guarded by a PostgreSQL advisory lock; applied names are recorded in `schema_versions`.

| Table | Key columns | Notes |
|---|---|---|
| users | id, email (unique), password_hash (Argon2id PHC), active | |
| sessions | id, user_id, refresh_hash (SHA-256), expires_at | Rotated on every refresh |
| login_windows | key_hash, started_at, attempts | HMAC of scope+value; 5-minute windows |
| firms | id, name, created_by | |
| firm_members | (firm_id, user_id), role ∈ owner/admin/accountant/client | Partial unique index: one owner per firm |
| workspaces | id, firm_id, name, description, **index_version** | `UNIQUE(firm_id,id)` enables composite FKs |
| workspace_members | (firm_id, workspace_id, user_id) | FK to firm_members with cascade on removal |
| documents | id, firm_id, workspace_id, sha256, mime_type, status, published_generation, page_count | `UNIQUE(firm_id,workspace_id,sha256)`; Ready requires a published generation |
| document_originals | document_id, content (BYTEA) | Private bytes |
| processing_jobs | id, document_id, generation, stage, status, attempts, lease_expires_at, error_code, error_message | `UNIQUE(document_id,generation)` |
| document_pages | (document_id, generation, page_number), transcription, method, metadata_json | metadata holds tables, warnings, OCR confidence |
| document_chunks | id, firm_id, workspace_id, document_id, generation, page_number, chunk_text, evidence_json, embedding_json | Composite FKs to document and page; embedding JSON = `{"model": ..., "v": [...]}` |
| extraction_snapshots | (document_id, generation), payload | Exact JSON served by extraction/export |
| search_history | id, user_id, workspace_id, question, response | Per-user, per-workspace conversation log |
| audit_events | firm_id, workspace_id, actor_id, action, subject_id | Written in the same transaction as the change |
| extracted_fields, invoices, invoice_lines, extraction_warnings, conversations, messages | | Reserved normalized tables; the prototype serves the snapshot JSON |

Money values are strings parsed with `Decimal` and kept exactly as printed; unreadable values are `null`.
