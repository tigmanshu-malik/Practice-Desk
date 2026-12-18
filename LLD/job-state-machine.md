# Job state machine

```mermaid
stateDiagram-v2
  [*] --> queued: upload commits document + job
  queued --> processing: worker claims (attempts+1, lease 30 min)
  processing --> ready: publish transaction (pages, chunks, snapshot, index_version+1)
  processing --> queued: transient provider error and attempts < 3 (not before now+20s×attempt)
  processing --> failed: permanent error, or transient error on attempt 3
  processing --> processing: lease expired, reclaimed by another worker (attempts < 3)
  processing --> failed: lease expired with attempts ≥ 3
  failed --> queued: authorised manual retry creates generation n+1 (max 3)
  ready --> [*]
```

Stages reported to the UI: `extraction` → `indexing` → `published`. Document status mirrors the job (`queued`, `processing`, `ready`, `failed`). A publish only succeeds if the job row (locked `FOR UPDATE`) still has the same attempt number, so a slow worker whose lease was taken over cannot overwrite newer results.
