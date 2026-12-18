# Retrieval evaluation

Run 2026-12-18 07:05 UTC against http://127.0.0.1:8000 with provider `offline`. 10 questions over the demo fixtures, each with one gold page.

| Metric | Value |
|---|---|
| Recall@1 | 8/10 (80%) |
| Recall@3 | 9/10 (90%) |
| Recall@8 (passages sent to the model) | 9/10 (90%) |
| MRR | 0.850 |

| Question | Gold page | Rank | Answer status | Gold page cited |
|---|---|---|---|---|
| What does the agreement say about credit notes and returns? | 02_vendor_agreement_24_pages.pdf p.18 | 1 | evidence_only | yes |
| How are mismatches between two operational sources reconciled? | 02_vendor_agreement_24_pages.pdf p.17 | 1 | evidence_only | yes |
| What is the case ID of the cold-chain incident? | 01_cold_chain_service_notice.pdf p.1 | not in top 8 | evidence_only | no |
| Which shipment is covered by the receiving packet? | 03_mixed_packet_handwritten_receiving_log.pdf p.1 | 1 | evidence_only | yes |
| Who manufactured the safety footwear? | 03_safety_footwear_invoice.pdf p.1 | 1 | evidence_only | yes |
| What amount is due on invoice NST-441? | 01_steel_tax_invoice.pdf p.2 | 2 | evidence_only | yes |
| What is the printed amount due on the Cedarline timber invoice? | 02_timber_handwritten_scan.pdf p.2 | 1 | evidence_only | yes |
| Which original invoice does credit note CN-RM-071 adjust? | 02_credit_note_with_original_reference.pdf p.1 | 1 | evidence_only | yes |
| What is the legal name in the GST registration record? | 03_manufacturer_registration_scan.pdf p.1 | 1 | evidence_only | yes |
| Who is the supplier on invoice QP-2026-031? | 03_scanned_invoice.png p.1 | 1 | evidence_only | yes |

Reproduce: `python evaluation/retrieval_and_performance.py --base <url> --password <demo password>`.
