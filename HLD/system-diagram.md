# System diagram

```mermaid
flowchart LR
  U[Browser: React app] -- HTTPS, bearer token --> API[FastAPI API]
  API -- SQL, tenant-filtered --> PG[(PostgreSQL: tenants, originals, jobs, pages, chunks, embeddings)]
  API -- answer cache --> R[(Redis)]
  API -- embed query / grounded answer --> G[Gemini API]
  W[Worker] -- claim job with lease, publish atomically --> PG
  W -- page transcription, chunk embeddings --> G
  W -- OCR + orientation --> T[Tesseract]
```

## Question flow
```mermaid
sequenceDiagram
  participant B as Browser
  participant A as API
  participant D as PostgreSQL
  participant C as Cache
  participant M as Gemini
  B->>A: POST /workspaces/{wid}/chat
  A->>D: session + workspace visibility + Ready chunks of this firm/workspace only
  A->>C: key(firm, workspace, user, role, index_version, filters, question, models)
  alt cache hit
    C-->>A: stored validated answer
  else miss
    A->>M: embed question
    A->>A: BM25 + cosine, reciprocal rank fusion, top 8
    A->>M: passages (as untrusted data) + question, JSON schema
    A->>A: verify every quote and number against stored passages
    A->>C: store
  end
  A->>D: append to history
  A-->>B: answer, claims, citations, conflicts, limitations
```
