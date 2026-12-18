# Retrieval pipeline (`app/retrieval.py`, `app/search.py`)

1. **Authorise and select candidates in SQL**: chunks joined to documents where firm, workspace, `status='ready'` and `published_generation = chunk.generation` match, optionally restricted to `document_ids` that were each authorised.
2. **Keyword ranking**: BM25 (k1 = 1.4, b = 0.75) over tokenised chunks with a small stop-word list.
3. **Semantic ranking**: the question is embedded with `RETRIEVAL_QUERY`; cosine similarity against chunk vectors from the *same* embedding model only (vectors from another model are ignored). Scores below 0.55 (Gemini) / 0.3 (offline) are discarded.
4. **Fusion**: reciprocal rank fusion (k = 60, equal weights); top `RETRIEVAL_TOP_K` (8) chunks go to answering.
5. **Answering**: see `citation-mapping.md`.

If query embedding fails, keyword ranking alone is used and the response says so (and is not cached).
