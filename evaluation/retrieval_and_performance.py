"""Retrieval quality (Recall@K, MRR) and latency measurements against a running deployment.

Usage: python evaluation/retrieval_and_performance.py --base http://127.0.0.1:8000 --password <DEMO_PASSWORD>
Writes evaluation/retrieval-evaluation.md and evaluation/performance-results.md.
"""
import argparse
import datetime
import statistics
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent
QUERIES = [
    ("Cedar Fulfilment", "What does the agreement say about credit notes and returns?", "02_vendor_agreement_24_pages.pdf", 18),
    ("Cedar Fulfilment", "How are mismatches between two operational sources reconciled?", "02_vendor_agreement_24_pages.pdf", 17),
    ("Cedar Fulfilment", "What is the case ID of the cold-chain incident?", "01_cold_chain_service_notice.pdf", 1),
    ("Cedar Fulfilment", "Which shipment is covered by the receiving packet?", "03_mixed_packet_handwritten_receiving_log.pdf", 1),
    ("Juniper Transit", "Who manufactured the safety footwear?", "03_safety_footwear_invoice.pdf", 1),
    ("Juniper Transit", "What amount is due on invoice NST-441?", "01_steel_tax_invoice.pdf", 2),
    ("Juniper Transit", "What is the printed amount due on the Cedarline timber invoice?", "02_timber_handwritten_scan.pdf", 2),
    ("Meridian Venue Works", "Which original invoice does credit note CN-RM-071 adjust?", "02_credit_note_with_original_reference.pdf", 1),
    ("Meridian Venue Works", "What is the legal name in the GST registration record?", "03_manufacturer_registration_scan.pdf", 1),
    ("OCR and Recovery", "Who is the supplier on invoice QP-2026-031?", "03_scanned_invoice.png", 1),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--password", required=True)
    a = ap.parse_args()
    c = httpx.Client(base_url=a.base.rstrip("/") + "/api/v1", timeout=180)
    tok = c.post("/auth/login", json={"email": "owner@northbridge.demo", "password": a.password}).json()["access_token"]
    c.headers["Authorization"] = "Bearer " + tok
    firm = c.get("/firms").json()[0]
    ws = {w["name"]: w["id"] for w in c.get(f"/firms/{firm['id']}/workspaces").json()}
    names = {}
    for wid in ws.values():
        for d in c.get(f"/workspaces/{wid}/documents?limit=100").json():
            names[d["id"]] = d["filename"]

    rows, rr, hits = [], [], {1: 0, 3: 0, 8: 0}
    latencies, provider = [], "?"
    for workspace, question, filename, page in QUERIES:
        t = time.perf_counter()
        res = c.post(f"/workspaces/{ws[workspace]}/chat", json={"question": question + " "}).json()
        latencies.append((time.perf_counter() - t) * 1000)
        provider = res["retrieval_metadata"]["provider"]
        ranked = [(names.get(r["document_id"]), r["page_number"]) for r in res.get("retrieval", [])]
        rank = next((i + 1 for i, x in enumerate(ranked) if x == (filename, page)), None)
        rr.append(1 / rank if rank else 0)
        for k in hits:
            hits[k] += 1 if rank and rank <= k else 0
        cited = sorted({(x["filename"], x["page_number"]) for x in res["citations"]})
        rows.append(f"| {question} | {filename} p.{page} | {rank or 'not in top 8'} | {res['answer_status']} | "
                    f"{'yes' if (filename, page) in cited else 'no'} |")
    n = len(QUERIES)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    (ROOT / "retrieval-evaluation.md").write_text("\n".join([
        "# Retrieval evaluation", "",
        f"Run {stamp} against {a.base} with provider `{provider}`. {n} questions over the demo fixtures, each with one gold page.", "",
        f"| Metric | Value |", "|---|---|",
        f"| Recall@1 | {hits[1]}/{n} ({hits[1]/n:.0%}) |", f"| Recall@3 | {hits[3]}/{n} ({hits[3]/n:.0%}) |",
        f"| Recall@8 (passages sent to the model) | {hits[8]}/{n} ({hits[8]/n:.0%}) |", f"| MRR | {sum(rr)/n:.3f} |", "",
        "| Question | Gold page | Rank | Answer status | Gold page cited |", "|---|---|---|---|---|", *rows, "",
        "Reproduce: `python evaluation/retrieval_and_performance.py --base <url> --password <demo password>`.", ""]))

    # Performance: cached vs uncached question latency, and processing durations from job timestamps.
    q = "What amount is due on invoice NST-441?"
    warm = [c.post(f"/workspaces/{ws['Juniper Transit']}/chat", json={"question": q}).json()["retrieval_metadata"] for _ in range(5)]
    jobs = []
    for did, fn in names.items():
        st = c.get(f"/documents/{did}/status").json()
        meta = c.get(f"/documents/{did}").json()
        if st["job"] and st["status"] == "ready":
            jobs.append((fn, meta["page_count"], st["job"]["updated_at"] - meta["created_at"]))
    (ROOT / "performance-results.md").write_text("\n".join([
        "# Performance results", "",
        f"Run {stamp} against {a.base}, provider `{provider}`. Single API process, single worker.", "",
        "| Measurement | Result |", "|---|---|",
        f"| Uncached question, end-to-end HTTP (median of {n}) | {statistics.median(latencies):.0f} ms (max {max(latencies):.0f} ms) |",
        f"| Cached question, server time (median of 4 repeats) | {statistics.median(m['duration_ms'] for m in warm[1:]):.2f} ms |",
        f"| Cache hit on repeats | {sum(m['cache_hit'] for m in warm[1:])}/4 |", "",
        "## Upload-to-Ready time per document (includes queue wait in a batch)", "",
        "| Document | Pages | Seconds |", "|---|---|---|",
        *[f"| {fn} | {pages} | {secs} |" for fn, pages, secs in sorted(jobs)], ""]))
    print(f"Recall@1 {hits[1]}/{n}, Recall@8 {hits[8]}/{n}, MRR {sum(rr)/n:.3f}; median latency {statistics.median(latencies):.0f} ms")


if __name__ == "__main__":
    main()
