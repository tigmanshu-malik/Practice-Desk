# Entity relationship diagram

```mermaid
erDiagram
  USERS ||--o{ SESSIONS : has
  USERS ||--o{ FIRM_MEMBERS : joins
  FIRMS ||--o{ FIRM_MEMBERS : has
  FIRMS ||--o{ WORKSPACES : owns
  WORKSPACES ||--o{ WORKSPACE_MEMBERS : assigns
  FIRM_MEMBERS ||--o{ WORKSPACE_MEMBERS : "assigned as"
  WORKSPACES ||--o{ DOCUMENTS : contains
  DOCUMENTS ||--|| DOCUMENT_ORIGINALS : stores
  DOCUMENTS ||--o{ PROCESSING_JOBS : "generation 1..n"
  PROCESSING_JOBS ||--o| EXTRACTION_SNAPSHOTS : publishes
  DOCUMENTS ||--o{ DOCUMENT_PAGES : "per generation"
  DOCUMENT_PAGES ||--o{ DOCUMENT_CHUNKS : "split into"
  USERS ||--o{ SEARCH_HISTORY : asks
  WORKSPACES ||--o{ SEARCH_HISTORY : scopes
  FIRMS ||--o{ AUDIT_EVENTS : records
```
