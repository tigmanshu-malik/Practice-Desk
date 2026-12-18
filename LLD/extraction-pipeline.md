# Extraction pipeline (`app/worker.py`, `app/structured.py`)

Per page:
1. **PDF with a text layer** (≥ 30 characters and images covering < 40% of the page): PyMuPDF text in reading order (`sort=True`) plus pdfplumber tables. Method `native`.
2. **Scanned PDF page or image**: render at 2× → EXIF transpose → Tesseract orientation detection (rotate 90/180/270 when confidence ≥ 1) → Tesseract OCR with mean word confidence. If a vision-capable provider is configured and confidence is below `VISION_OCR_CONFIDENCE_THRESHOLD` (default 100, i.e. every scanned page), Gemini transcribes the page verbatim (handwriting included, `[illegible]` for unreadable parts). Method `ocr` or `vision`; both always carry a "verify against the original" warning. Mixed pages keep the digital text layer and append the scan transcription.

Structured fields (conservative, never inferred):
* Two-column layouts are split at gaps of 3+ spaces and each cell is attributed to the section header above it (`SUPPLIER/BILLED FROM` vs `BUYER`, `CONSIGNEE`, `REFERENCE`), so **supplier** and **manufacturer** are never confused.
* Fields: `invoice_number`, `original_invoice`, `vendor_name`, `vendor_gstin`, `manufacturer`, `subtotal`, `tax_total` (with components), `reported_total`, each with page and anchor text.
* Summary tables split by OCR into a block of labels and a block of amounts are re-paired in order.
* Line items from tables (header-mapped) or from text rows (`HSN qty UOM rate GST% amount`); unreadable quantities stay `null` with a warning.
* Checks that only **warn**: qty × rate ≠ amount; sum of lines ≠ subtotal; subtotal + tax ≠ printed total (e.g. the timber invoice: 232,036.00 + 41,766.48 = 273,802.48 vs printed 273,877.48, difference 75.00). Printed values are never changed.

Chunking: line-aware chunks of ~900 characters with ~150 characters overlap per page, plus table row groups (8 rows) that repeat the header so every row keeps its column meaning. Each chunk is embedded with its filename and page as context.
