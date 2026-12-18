# Performance results

Run 2026-12-18 07:05 UTC against http://127.0.0.1:8000, provider `offline`. Single API process, single worker.

| Measurement | Result |
|---|---|
| Uncached question, end-to-end HTTP (median of 10) | 27 ms (max 31 ms) |
| Cached question, server time (median of 4 repeats) | 0.28 ms |
| Cache hit on repeats | 4/4 |

## Upload-to-Ready time per document (includes queue wait in a batch)

| Document | Pages | Seconds |
|---|---|---|
| 01_cold_chain_service_notice.pdf | 2 | 12 |
| 01_steel_distributor_invoice.pdf | 2 | 17 |
| 01_steel_tax_invoice.pdf | 1 | 0 |
| 01_steel_tax_invoice.pdf | 2 | 5 |
| 01_text_invoice.pdf | 1 | 15 |
| 02_credit_note_with_original_reference.pdf | 1 | 1 |
| 02_timber_handwritten_scan.pdf | 2 | 11 |
| 02_vendor_agreement_24_pages.pdf | 24 | 6 |
| 03_manufacturer_registration_scan.pdf | 1 | 19 |
| 03_mixed_packet_handwritten_receiving_log.pdf | 2 | 17 |
| 03_safety_footwear_invoice.pdf | 1 | 19 |
| 03_scanned_invoice.png | 1 | 1 |
| 04_GST_sectionwise_invoice_register.pdf | 7 | 12 |
| eval_text_invoice.pdf | 1 | 1 |
| eval_text_invoice_2.pdf | 1 | 0 |
| timber_invoice_handwritten_page.png | 1 | 15 |
| timber_invoice_handwritten_rotated.jpg | 1 | 4 |
