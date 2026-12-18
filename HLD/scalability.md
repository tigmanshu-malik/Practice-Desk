# Scalability

Target: thousands of accountants across hundreds of firms, each workspace holding tens to low thousands of documents.

| Pressure | Prototype behaviour | Scale-out step (no redesign needed) |
|---|---|---|
| API requests | Stateless FastAPI; any number of replicas behind a load balancer | Horizontal replicas; sessions are in the database, cache in Redis |
| Processing throughput | One worker loop; `FOR UPDATE SKIP LOCKED` already lets many workers share the queue safely | Run N worker replicas; add per-firm fairness (round-robin by firm in the claim query) |
| Vector search | Cosine over authorised chunks in Python (fine to ~20k chunks per workspace) | Move `embedding_json` to a `vector(768)` column with pgvector HNSW index; the SQL tenant filter stays in the same query |
| Keyword search | BM25 in Python over the same candidate set | PostgreSQL `tsvector` column + GIN index, or keep BM25 over the top pgvector/tsvector candidates |
| Originals in BYTEA | Simple, transactional | Swap `originals.py` to S3-compatible storage with the same interface; keep the SHA-256 key |
| Gemini rate limits | Per-call exponential backoff; transient failures requeue the job | Token-bucket per provider key, batch embeddings (already batched by 100) |
| Cache | Redis, keys scoped by `index_version` | Redis cluster; keys need no invalidation traffic |

Nothing in the data model assumes a single node: tenant keys are on every row, jobs are leased, and publication is one transaction.
