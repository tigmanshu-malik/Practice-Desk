CREATE TABLE users (
    id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)), created_at BIGINT NOT NULL
);
CREATE TABLE sessions (
    id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
    refresh_hash TEXT NOT NULL UNIQUE, expires_at BIGINT NOT NULL
);
CREATE TABLE login_windows (
    key_hash TEXT PRIMARY KEY, started_at BIGINT NOT NULL, attempts INTEGER NOT NULL
);
CREATE TABLE firms (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, created_by TEXT NOT NULL REFERENCES users(id),
    created_at BIGINT NOT NULL
);
CREATE TABLE firm_members (
    firm_id TEXT NOT NULL REFERENCES firms(id), user_id TEXT NOT NULL REFERENCES users(id),
    role TEXT NOT NULL CHECK(role IN ('owner','admin','accountant','client')),
    PRIMARY KEY(firm_id,user_id)
);
CREATE UNIQUE INDEX one_owner_per_firm ON firm_members(firm_id) WHERE role='owner';
CREATE TABLE workspaces (
    id TEXT PRIMARY KEY, firm_id TEXT NOT NULL REFERENCES firms(id),
    name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', index_version BIGINT NOT NULL DEFAULT 0,
    created_at BIGINT NOT NULL, UNIQUE(firm_id,id)
);
CREATE TABLE workspace_members (
    firm_id TEXT NOT NULL, workspace_id TEXT NOT NULL, user_id TEXT NOT NULL,
    PRIMARY KEY(firm_id,workspace_id,user_id),
    FOREIGN KEY(firm_id,workspace_id) REFERENCES workspaces(firm_id,id),
    FOREIGN KEY(firm_id,user_id) REFERENCES firm_members(firm_id,user_id) ON DELETE CASCADE
);
CREATE TABLE audit_events (
    id TEXT PRIMARY KEY, firm_id TEXT NOT NULL REFERENCES firms(id), workspace_id TEXT,
    actor_id TEXT NOT NULL REFERENCES users(id), action TEXT NOT NULL, subject_id TEXT NOT NULL,
    occurred_at BIGINT NOT NULL,
    FOREIGN KEY(firm_id,workspace_id) REFERENCES workspaces(firm_id,id)
);
CREATE INDEX memberships_by_user ON firm_members(user_id,firm_id);
