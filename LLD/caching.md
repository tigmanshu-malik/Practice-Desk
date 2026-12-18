# Caching (`app/cache.py`)

* Key = SHA-256 of (firm, workspace, user, role, workspace `index_version`, sorted document filter, normalised question, pipeline version, provider, model, embedding model).
* `index_version` is incremented in the same transaction that publishes a document, so any new Ready generation makes old entries unreachable: no invalidation messages are needed and stale evidence cannot be served.
* Store: Redis (`SET ... EX 300`), falling back to a 256-entry in-process LRU if Redis is unreachable (re-probed every 30 s).
* Not cached: responses where semantic search was unavailable. History is written for every question, cached or not, and responses expose `retrieval_metadata.cache_hit`.
* Per-user and per-role keys mean a cached answer can never cross users even inside one workspace.
