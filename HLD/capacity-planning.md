# Capacity planning (estimates)

Assumptions: 2,000 accountants, 300 firms, 10 active client workspaces per accountant-month, 50 documents per workspace, average 4 pages, 10 questions per accountant per working day.

| Quantity | Estimate |
|---|---|
| Documents per month | 2,000 × 10 × 50 ÷ 12 ≈ 85k (initial onboarding spikes higher) |
| Pages per month | ≈ 340k |
| Chunks (≈ 6 per page) | ≈ 2M per month, 768-dim float vectors ≈ 6 GB/month in pgvector |
| Originals | ≈ 100 KB–1 MB each → 10–80 GB/month (move to object storage beyond ~200 GB) |
| Questions per day | ≈ 20k, peak ≈ 10/second |
| Worker time | Native PDF page ≈ 0.1 s; OCR page ≈ 1–3 s; vision page ≈ 3–6 s. 340k pages/month with 30% scans needs ~4 worker vCPUs at steady state |

Measured in this repository (single container, offline provider): native PDFs 0.1–1.2 s per document, scanned/handwritten images 1–5 s per document, question latency 3–60 ms uncached and < 1 ms cached. Gemini adds network latency (typically 1–4 s per answer). See `evaluation/performance-results.md`.
