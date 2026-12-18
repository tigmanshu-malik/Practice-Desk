# Known limitations

* **Vector search is computed in the API** over authorised chunk vectors stored as JSON; adequate for the demo scale, pgvector is the planned scale path (HLD/scalability.md).
* **Handwriting**: without a Gemini key, handwritten regions are only as good as Tesseract and are flagged for review. With a key, scanned pages are transcribed by Gemini and still flagged.
* **Structured fields** target invoice-like documents (GST style). Other document types are fully searchable but get no typed fields.
* **The rate limiter is per process**; multiple API replicas would need a Redis-backed limiter.
* **Members must register before they can be added**; there is no email invitation flow.
* **Page images of rotated photos** are shown as uploaded (OCR uses the corrected orientation).
* **Normalized invoice tables** (`invoices`, `invoice_lines`, `extracted_fields`) exist in the schema but the prototype serves the published snapshot JSON.
* **Docker image build** is defined and exercised by CI; it could not be executed inside the development sandbox because the sandbox blocks package mirrors for container builds.
