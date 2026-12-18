# Extraction evaluation (demo fixtures)

Observed from the published extraction snapshots of the seeded demo (offline provider: Tesseract only; with Gemini, scanned pages are additionally transcribed by the vision model).

| Fixture | Method | Fields recovered | Notes |
|---|---|---|---|
| 01_steel_tax_invoice.pdf | native | invoice NST-441, vendor Northforge Steelworks, GSTIN, manufacturer, subtotal 95,260.00, IGST 17,146.80, total 112,406.80, 30 line rows | totals reconcile, no warning |
| 02_timber_handwritten_scan.pdf | OCR | invoice CT-205, vendor Cedarline Timber Company, subtotal 232,036.00, IGST 41,766.48, printed total 273,877.48, 24 rows | **Warning: printed total differs by 75.00**; OCR misreads such as "1B" give `quantity: null` with a warning |
| 03_safety_footwear_invoice.pdf | native | vendor Dockstep Industrial Footwear vs manufacturer Lockstep Footwear Works | role separation correct |
| 01_steel_distributor_invoice.pdf | native | invoice RM-071, vendor Rivetlane Metals Distribution, manufacturer Arcbeam Rolling Works, totals | |
| 02_credit_note_with_original_reference.pdf | native | CN-RM-071 → original invoice RM-071, negative subtotal/tax/total reconcile | |
| 03_manufacturer_registration_scan.pdf | OCR | full text searchable (legal name Arcbeam Rolling Works) | not an invoice; no invoice fields expected |
| 04_GST_sectionwise_invoice_register.pdf | native | 173 table rows with headers across 7 pages | matches the fixture's stated 173 rows |
| 02_vendor_agreement_24_pages.pdf | native | 24 pages, 116 chunks | clause retrieval: see retrieval-evaluation.md |
| 03_mixed_packet_handwritten_receiving_log.pdf | native + OCR | digital cover + handwritten register page flagged for review | handwriting quality depends on vision model |
| 01_text_invoice.pdf (unseen layout) | native | JT-2026-014, subtotal 11,590.00, total 11,890.00 | |
| 03_scanned_invoice.png | OCR | QP-2026-031, supplier text | |
| timber_invoice_handwritten_rotated.jpg | OCR after 90° rotation | same fields as the upright scan | rotation detected automatically |
| corrupted_invoice_expected_failure.pdf | — | rejected at upload with HTTP 422 "not a readable PDF" | controlled failure |
