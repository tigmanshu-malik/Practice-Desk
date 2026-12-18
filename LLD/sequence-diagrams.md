# Sequence diagrams

## Upload and processing
```mermaid
sequenceDiagram
  participant B as Browser
  participant A as API
  participant D as PostgreSQL
  participant W as Worker
  participant G as Gemini
  B->>A: POST /workspaces/{wid}/documents (multipart)
  A->>A: stream with byte limit, detect type, validate pages/pixels, SHA-256
  A->>D: one transaction: document (or existing duplicate), original, job(queued), audit
  A-->>B: 202 items
  loop every second
    W->>D: claim queued job FOR UPDATE SKIP LOCKED, set lease
  end
  W->>D: read original
  W->>W: native text / tables / OCR + orientation
  W->>G: transcribe scanned pages, embed chunks
  W->>D: one transaction: pages, chunks, snapshot, document ready, index_version+1
  B->>A: GET /workspaces/{wid}/documents (polling every 3 s)
```

## Question
See `HLD/system-diagram.md`.
