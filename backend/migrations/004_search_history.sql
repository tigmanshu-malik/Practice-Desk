CREATE TABLE search_history (
 id TEXT PRIMARY KEY,
 user_id TEXT NOT NULL REFERENCES users(id),
 workspace_id TEXT NOT NULL REFERENCES workspaces(id),
 question TEXT NOT NULL,
 response TEXT NOT NULL,
 created_at BIGINT NOT NULL
);
CREATE INDEX search_history_scope ON search_history(user_id,workspace_id,created_at);
