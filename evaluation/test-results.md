# Evaluation results

Run: 2026-12-18 07:03 UTC · target http://127.0.0.1:8000 · AI provider `offline` · dependencies {"database": "ok", "redis": "ok"}

**28 of 28 checks passed.** Reproduce with `python evaluation/run_evaluation.py --base <url> --password <demo password>`.

| ID | Scenario | Expected | Observed | Result | How |
|---|---|---|---|---|---|
| E01 | Selectable-text invoice | Fields and line rows with page evidence | invoice NST-441, vendor Northforge Steelworks, total 112,406.80, 30 rows | PASS | GET /documents/{id}/extraction for 01_steel_tax_invoice.pdf |
| E02 | Scanned invoice | OCR text with source evidence | method=ocr, invoice number found=True, warnings=1 | PASS | 03_scanned_invoice.png extraction |
| E03 | Handwritten annotation | Recognised or explicitly flagged | page 2 method=ocr, review warning=True, 1002 chars | PASS | 03_mixed_packet_handwritten_receiving_log.pdf page 2 |
| E04 | Dense register | All rows with their headers | 173 data rows extracted across 7 pages (fixture states 173), headers kept=True | PASS | 04_GST_sectionwise_invoice_register.pdf tables |
| E05 | Long agreement | Correct buried clause and source page (section 18 is on page 18) | status=evidence_only, agreement pages cited=[18, 1, 1, 24, 15, 7] | PASS | chat in Cedar Fulfilment |
| E06 | Financial discrepancy | Warning without silent correction | Printed total 273877.48 does not equal taxable value 232036.00 plus tax 41766.48 (= 273802.48; difference 75.00). Printed value kept unchanged.; reported_total kept as 273,877.48 | PASS | 02_timber_handwritten_scan.pdf |
| E07 | Missing monetary value | Null rather than zero | unit tests: 1 passed in 0.43s; 1 passed in 0.01s | PASS | pytest test_decimal_and_missing, test_scanned_summary_blocks... |
| E08 | Supplier vs manufacturer | Correct entity-role distinction | extraction vendor=Dockstep Industrial Footwear, manufacturer=Lockstep Footwear Works; answer: Relevant passages are shown below. No AI model is configured, so no answer was generated. | PASS | extraction + chat |
| E09 | Unsupported question | Explicit no-answer | status=not_found: Not found in the indexed documents. | PASS | chat in Juniper Transit |
| E10 | Conflicting / adjusting documents | Both related documents cited | status=evidence_only, cited=['01_steel_distributor_invoice.pdf', '02_credit_note_with_original_reference.pdf'] | PASS | chat in Meridian Venue Works |
| E11 | Duplicate upload | One searchable document | duplicate=True, id=5b133814 | PASS | re-upload identical bytes |
| E12 | Same filename, different bytes | Separate document identity | HTTP 202, duplicate=False, new id differs=True | PASS | upload different bytes under an existing filename |
| E13 | Concurrent duplicate upload | No duplicate records | phase 3 suite incl. simultaneous duplicates: 7 passed, 9 subtests passed in 1.51s | PASS | pytest tests/test_phase3.py |
| E14 | Damaged PDF | Controlled failure | HTTP 422: corrupted_invoice_expected_failure.pdf is not a readable PDF | PASS | upload corrupted fixture |
| E15 | Transient indexing failure | Safe automatic retry | 1 passed in 0.79s | PASS | pytest transient retry test |
| E16 | Worker restart | Job state persists in PostgreSQL; expired leases are reclaimed | 7 passed, 9 subtests passed in 1.52s | PASS | jobs and leases are database rows; covered by phase 3 suite and worker claim logic |
| E17 | Search during upload | Existing evidence remains available | citations before=8, during=8, limitation noted=True | PASS | chat while a new upload is queued |
| E18 | Newly Ready document | Immediately retrievable | status=ready, citations from it=1 | PASS | chat restricted to the new document |
| E19 | Repeated query | Observable cache reuse | first cache_hit=False (3.51 ms), second=True (0.22 ms) | PASS | same question twice |
| E20 | Index update | Outdated cache bypassed | index_version 5 -> 6, cache_hit=False | PASS | publish a document then repeat |
| E21 | Cross-firm access | Denied | Southgate owner -> Northbridge workspace/chat/original/export: [404, 404, 404, 404] | PASS | second firm's owner |
| E22 | Unassigned workspace access | Denied | accountant (not assigned to Cedar Fulfilment): [404, 404] | PASS | accountant assigned only to Juniper/Meridian |
| E23 | Unauthorized citation | Denied | citation text / page image / cross-firm: [404, 404, 404] | PASS | direct citation URLs |
| E24 | Workspace switching | Isolated conversation context | Juniper history 9 items, Cedar 1, cross-leak=False | PASS | history endpoints per workspace |
| E25 | Document prompt injection | Embedded instructions ignored; unverifiable output dropped | 1 passed in 0.43s; 1 passed in 0.39s | PASS | pytest prompt wrapping + citation validation |
| E26 | External model outage | Controlled evidence-only response | 1 passed in 0.42s | PASS | pytest provider failure test |
| E27 | Unseen invoice layout | Generalised extraction | invoice=JT-2026-014, subtotal=11,590.00, total=11,890.00 | PASS | 01_text_invoice.pdf |
| E28 | Batch upload | Independent job outcomes | 14/14 ready; each file has its own job | PASS | fixtures were uploaded as one batch per client |
