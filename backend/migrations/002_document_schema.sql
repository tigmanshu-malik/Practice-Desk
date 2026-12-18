CREATE TABLE documents (
    id TEXT PRIMARY KEY, firm_id TEXT NOT NULL, workspace_id TEXT NOT NULL,
    filename TEXT NOT NULL, mime_type TEXT NOT NULL, sha256 TEXT NOT NULL,
    storage_key TEXT NOT NULL UNIQUE, size_bytes BIGINT NOT NULL CHECK(size_bytes>0),
    page_count INTEGER CHECK(page_count>0), created_by TEXT NOT NULL REFERENCES users(id),
    created_at BIGINT NOT NULL, published_generation INTEGER,
    status TEXT NOT NULL CHECK(status IN ('queued','processing','ready','failed')),
    CHECK(status <> 'ready' OR published_generation IS NOT NULL),
    UNIQUE(firm_id,workspace_id,id), UNIQUE(firm_id,workspace_id,sha256),
    FOREIGN KEY(firm_id,workspace_id) REFERENCES workspaces(firm_id,id)
);
CREATE TABLE processing_jobs (
    id TEXT PRIMARY KEY, firm_id TEXT NOT NULL, workspace_id TEXT NOT NULL, document_id TEXT NOT NULL,
    generation INTEGER NOT NULL, stage TEXT NOT NULL, status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
    error_code TEXT, error_message TEXT, lease_expires_at BIGINT, created_at BIGINT NOT NULL, updated_at BIGINT NOT NULL,
    UNIQUE(document_id,generation),
    FOREIGN KEY(firm_id,workspace_id,document_id) REFERENCES documents(firm_id,workspace_id,id)
);
CREATE TABLE document_pages (
    document_id TEXT NOT NULL REFERENCES documents(id), generation INTEGER NOT NULL,
    page_number INTEGER NOT NULL CHECK(page_number>=1), transcription TEXT NOT NULL,
    method TEXT NOT NULL, metadata_json TEXT NOT NULL, PRIMARY KEY(document_id,generation,page_number)
);
CREATE TABLE extracted_fields (
    id TEXT PRIMARY KEY, document_id TEXT NOT NULL, generation INTEGER NOT NULL, page_number INTEGER NOT NULL,
    name TEXT NOT NULL, raw_value TEXT, normalized_value TEXT, confidence_json TEXT, evidence_json TEXT NOT NULL,
    FOREIGN KEY(document_id,generation,page_number) REFERENCES document_pages(document_id,generation,page_number)
);
CREATE TABLE invoices (
    document_id TEXT NOT NULL REFERENCES documents(id), generation INTEGER NOT NULL,
    currency TEXT, reported_total NUMERIC, field_evidence_json TEXT NOT NULL, PRIMARY KEY(document_id,generation)
);
CREATE TABLE invoice_lines (
    document_id TEXT NOT NULL, generation INTEGER NOT NULL, line_number INTEGER NOT NULL,
    page_number INTEGER NOT NULL, description TEXT, quantity NUMERIC, unit_price NUMERIC, amount NUMERIC,
    evidence_json TEXT NOT NULL, PRIMARY KEY(document_id,generation,line_number),
    FOREIGN KEY(document_id,generation) REFERENCES invoices(document_id,generation),
    FOREIGN KEY(document_id,generation,page_number) REFERENCES document_pages(document_id,generation,page_number)
);
CREATE TABLE extraction_warnings (
    id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id), generation INTEGER NOT NULL,
    warning_code TEXT NOT NULL, details TEXT NOT NULL, evidence_json TEXT NOT NULL
);
CREATE TABLE document_chunks (
    id TEXT PRIMARY KEY, firm_id TEXT NOT NULL, workspace_id TEXT NOT NULL, document_id TEXT NOT NULL,
    generation INTEGER NOT NULL, page_number INTEGER NOT NULL, parent_section_id TEXT, chunk_text TEXT NOT NULL,
    evidence_json TEXT NOT NULL, embedding_json TEXT,
    FOREIGN KEY(firm_id,workspace_id,document_id) REFERENCES documents(firm_id,workspace_id,id),
    FOREIGN KEY(document_id,generation,page_number) REFERENCES document_pages(document_id,generation,page_number)
);
CREATE TABLE conversations (
    id TEXT PRIMARY KEY, firm_id TEXT NOT NULL, workspace_id TEXT NOT NULL, user_id TEXT NOT NULL REFERENCES users(id),
    FOREIGN KEY(firm_id,workspace_id) REFERENCES workspaces(firm_id,id)
);
CREATE TABLE messages (
    id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL REFERENCES conversations(id),
    role TEXT NOT NULL, content TEXT NOT NULL, citations_json TEXT NOT NULL, created_at BIGINT NOT NULL
);
