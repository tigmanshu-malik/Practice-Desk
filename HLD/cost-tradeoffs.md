# Cost trade-offs

| Choice | Cost effect | Trade-off |
|---|---|---|
| Gemini Flash for answers, transcription | Low per-token price; one call per uncached question | Quality is high for grounded extraction; validation layer protects against hallucination |
| Vision only for scanned pages (`VISION_OCR_CONFIDENCE_THRESHOLD`) | Native PDFs never call the model for transcription | Default 100 sends every scanned page to vision for best handwriting accuracy; lower it (e.g. 80) to only escalate low-confidence OCR |
| 768-dim embeddings | Half the storage of 1536 dims | Negligible recall loss for short accounting passages |
| Answer cache keyed by `index_version` | Repeated questions cost nothing | Cache entries die naturally when documents change |
| Postgres as queue and blob store | One managed service instead of three | Blob growth must move to S3 at scale |
| Offline provider | Zero external cost for development and CI | No generated answers, keyword-quality semantic search |
