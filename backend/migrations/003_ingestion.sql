CREATE TABLE document_originals (
    document_id TEXT PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
    content BYTEA NOT NULL
);
CREATE TABLE extraction_snapshots (
    document_id TEXT NOT NULL,
    generation INTEGER NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY(document_id,generation),
    FOREIGN KEY(document_id,generation) REFERENCES processing_jobs(document_id,generation)
);
CREATE INDEX jobs_for_dispatch ON processing_jobs(status,created_at,id);
CREATE INDEX documents_by_workspace ON documents(firm_id,workspace_id,created_at,id);
