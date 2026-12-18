"""Repeatable evaluation of the E01-E28 matrix against a running Practice Desk deployment.

Prerequisites: the API and worker are running, demo data is seeded (python -m app.seed) and the fixtures
are loaded (scripts/load_demo.py). Checks that need fault injection (worker restart, transient failure,
model outage, concurrent uploads) run the matching automated test with pytest and record its outcome.

Usage:
  python evaluation/run_evaluation.py --base http://127.0.0.1:8000 --password <DEMO_PASSWORD> [--out evaluation/test-results.md]
"""
import argparse
import datetime
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "fixtures" / "UBI_SDE_Dense_Demo_Fixtures"
results = []


def record(eid, scenario, expected, observed, passed, how):
    results.append({"id": eid, "scenario": scenario, "expected": expected, "observed": observed,
                    "status": "PASS" if passed is True else "FAIL" if passed is False else passed, "how": how})
    print(f"{eid} {results[-1]['status']:5} {scenario}: {observed[:140]}")


class Session:
    def __init__(self, base, email, password):
        self.c = httpx.Client(base_url=base.rstrip("/") + "/api/v1", timeout=180)
        r = self.c.post("/auth/login", json={"email": email, "password": password})
        r.raise_for_status()
        self.c.headers["Authorization"] = "Bearer " + r.json()["access_token"]

    def get(self, path, **kw):
        return self.c.get(path, **kw)

    def post(self, path, **kw):
        return self.c.post(path, **kw)


def pytest_case(node):
    env = dict(os.environ, SECRET_KEY=os.urandom(32).hex(), DATABASE_URL="sqlite:////tmp/eval-tests.db",
               REDIS_URL="redis://localhost:6379/15", APP_ENV="test", AI_PROVIDER="offline")
    env.pop("PRACTICE_TEST_DATABASE_URL", None)
    proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:warnings", node], cwd=ROOT / "backend",
                          env=env, capture_output=True, text=True)
    tail = (proc.stdout.strip().splitlines() or ["no output"])[-1]
    return proc.returncode == 0, tail


def ask(s, wid, q, docs=None):
    r = s.post(f"/workspaces/{wid}/chat", json={"question": q, "document_ids": docs or []})
    r.raise_for_status()
    return r.json()


def cites(ans):
    return [(c["filename"], c["page_number"]) for c in ans["citations"]]


def wait_ready(s, did, timeout=300):
    end = time.time() + timeout
    while time.time() < end:
        st = s.get(f"/documents/{did}/status").json()["status"]
        if st in ("ready", "failed"):
            return st
        time.sleep(2)
    return "timeout"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--password", required=True)
    ap.add_argument("--out", default=str(ROOT / "evaluation" / "test-results.md"))
    a = ap.parse_args()

    owner = Session(a.base, "owner@northbridge.demo", a.password)
    other = Session(a.base, "owner@southgate.demo", a.password)
    staff = Session(a.base, "accountant@northbridge.demo", a.password)
    firm = owner.get("/firms").json()[0]
    ws = {w["name"]: w["id"] for w in owner.get(f"/firms/{firm['id']}/workspaces").json()}
    docs = {}
    for name, wid in ws.items():
        for d in owner.get(f"/workspaces/{wid}/documents?limit=100").json():
            docs[d["filename"]] = dict(d, workspace=wid)
    health = httpx.get(a.base.rstrip("/") + "/api/v1/health/dependencies").json()
    provider = ask(owner, ws["Juniper Transit"], "warm up provider check")["retrieval_metadata"]["provider"]

    def extraction(fn):
        return owner.get(f"/documents/{docs[fn]['id']}/extraction").json()

    # E01 selectable-text invoice
    e = extraction("01_steel_tax_invoice.pdf")["structured"]
    f = {k: v["value"] for k, v in e["fields"].items()}
    ok = f.get("invoice_number") == "NST-441" and f.get("vendor_name") == "Northforge Steelworks" and \
        f.get("reported_total") == "112,406.80" and len(e["line_items"]) >= 20
    record("E01", "Selectable-text invoice", "Fields and line rows with page evidence",
           f"invoice {f.get('invoice_number')}, vendor {f.get('vendor_name')}, total {f.get('reported_total')}, {len(e['line_items'])} rows", ok,
           "GET /documents/{id}/extraction for 01_steel_tax_invoice.pdf")

    # E02 scanned invoice
    x = extraction("03_scanned_invoice.png")
    p = x["pages"][0]
    ok = p["method"] in ("ocr", "vision") and "QP-2026-031" in p["transcription"]
    record("E02", "Scanned invoice", "OCR text with source evidence",
           f"method={p['method']}, invoice number found={'QP-2026-031' in p['transcription']}, warnings={len(p['warnings'])}", ok,
           "03_scanned_invoice.png extraction")

    # E03 handwritten annotation
    x = extraction("03_mixed_packet_handwritten_receiving_log.pdf")
    p2 = x["pages"][1]
    flagged = any("verify against the original" in w for w in p2["warnings"])
    record("E03", "Handwritten annotation", "Recognised or explicitly flagged",
           f"page 2 method={p2['method']}, review warning={flagged}, {len(p2['transcription'])} chars", flagged,
           "03_mixed_packet_handwritten_receiving_log.pdf page 2")

    # E04 dense register
    x = extraction("04_GST_sectionwise_invoice_register.pdf")
    table_rows = sum(len(t) - 1 for pg in x["pages"] for t in pg["tables"] if t)
    headered = all(t[0] and any(h for h in t[0]) for pg in x["pages"] for t in pg["tables"] if t)
    record("E04", "Dense register", "All rows with their headers",
           f"{table_rows} data rows extracted across {len(x['pages'])} pages (fixture states 173), headers kept={headered}",
           table_rows >= 173 and headered, "04_GST_sectionwise_invoice_register.pdf tables")

    # E05 long agreement, buried clause
    ans = ask(owner, ws["Cedar Fulfilment"], "What does the agreement say about credit notes and returns?")
    pages = [pg for fn, pg in cites(ans) if fn.startswith("02_vendor_agreement")]
    record("E05", "Long agreement", "Correct buried clause and source page (section 18 is on page 18)",
           f"status={ans['answer_status']}, agreement pages cited={pages[:6]}", 18 in pages, "chat in Cedar Fulfilment")

    # E06 financial discrepancy
    x = extraction("02_timber_handwritten_scan.pdf")["structured"]
    msgs = [w["message"] for w in x["warnings"] if "Printed total" in w["message"]]
    record("E06", "Financial discrepancy", "Warning without silent correction",
           (msgs[0] if msgs else "no reconciliation warning") + f"; reported_total kept as {x['fields'].get('reported_total', {}).get('value')}",
           bool(msgs) and x["fields"].get("reported_total", {}).get("value") == "273,877.48", "02_timber_handwritten_scan.pdf")

    # E07 missing monetary value
    ok, tail = pytest_case("tests/test_local_features.py::test_decimal_and_missing")
    ok2, tail2 = pytest_case("tests/test_extraction.py::test_scanned_summary_blocks_and_discrepancy_warning_without_correction")
    record("E07", "Missing monetary value", "Null rather than zero", f"unit tests: {tail}; {tail2}", ok and ok2,
           "pytest test_decimal_and_missing, test_scanned_summary_blocks...")

    # E08 supplier vs manufacturer
    e = extraction("03_safety_footwear_invoice.pdf")["structured"]["fields"]
    vendor, maker = e.get("vendor_name", {}).get("value"), e.get("manufacturer", {}).get("value")
    ans = ask(owner, ws["Juniper Transit"], "Who is the supplier and who is the manufacturer on the safety footwear invoice?")
    record("E08", "Supplier vs manufacturer", "Correct entity-role distinction",
           f"extraction vendor={vendor}, manufacturer={maker}; answer: {ans['answer'][:160]}",
           vendor == "Dockstep Industrial Footwear" and maker == "Lockstep Footwear Works", "extraction + chat")

    # E09 unsupported question
    ans = ask(owner, ws["Juniper Transit"], "What is the CEO's home address and blood group?")
    record("E09", "Unsupported question", "Explicit no-answer", f"status={ans['answer_status']}: {ans['answer'][:120]}",
           ans["answer_status"] in ("not_found",) or (provider == "offline" and ans["answer_status"] == "evidence_only" and not ans["claims"]),
           "chat in Juniper Transit")

    # E10 conflicting documents
    ans = ask(owner, ws["Meridian Venue Works"], "What is the net amount owed for invoice RM-071 after the credit note? Do the documents disagree?")
    files = {fn for fn, _ in cites(ans)}
    ok = {"01_steel_distributor_invoice.pdf", "02_credit_note_with_original_reference.pdf"} <= files
    record("E10", "Conflicting / adjusting documents", "Both related documents cited",
           f"status={ans['answer_status']}, cited={sorted(files)}", ok if provider != "offline" else (ok or "N/A (no LLM)"),
           "chat in Meridian Venue Works")

    # E11 duplicate upload, E12 same name different bytes
    wid = ws["OCR and Recovery"]
    blob = (FIX / "04_OCR_And_Recovery" / "01_text_invoice.pdf").read_bytes()
    r = owner.post(f"/workspaces/{wid}/documents", files=[("files", ("01_text_invoice.pdf", blob, "application/pdf"))]).json()
    record("E11", "Duplicate upload", "One searchable document", f"duplicate={r['items'][0]['duplicate']}, id={r['items'][0]['document_id'][:8]}",
           r["items"][0]["duplicate"] is True, "re-upload identical bytes")
    jw0 = ws["Juniper Transit"]
    r2 = owner.post(f"/workspaces/{jw0}/documents", files=[("files", ("01_steel_tax_invoice.pdf", blob + b"\n% E12 variant\n", "application/pdf"))])
    item = r2.json()["items"][0] if r2.status_code == 202 else {}
    record("E12", "Same filename, different bytes", "Separate document identity",
           f"HTTP {r2.status_code}, duplicate={item.get('duplicate')}, new id differs={item.get('document_id') != docs['01_steel_tax_invoice.pdf']['id']}",
           r2.status_code == 202 and item.get("duplicate") is False, "upload different bytes under an existing filename")

    # E13 concurrent duplicate upload
    ok, tail = pytest_case("tests/test_phase3.py")
    record("E13", "Concurrent duplicate upload", "No duplicate records", f"phase 3 suite incl. simultaneous duplicates: {tail}", ok, "pytest tests/test_phase3.py")

    # E14 damaged PDF
    bad = (FIX / "04_OCR_And_Recovery" / "corrupted_invoice_expected_failure.pdf").read_bytes()
    r = owner.post(f"/workspaces/{wid}/documents", files=[("files", ("corrupted_invoice_expected_failure.pdf", bad, "application/pdf"))])
    record("E14", "Damaged PDF", "Controlled failure", f"HTTP {r.status_code}: {r.json().get('detail')}", r.status_code == 422, "upload corrupted fixture")

    # E15/E16 transient failure and worker restart
    ok, tail = pytest_case("tests/test_answering.py::AnsweringApi::test_transient_failures_retry_then_fail_and_permanent_embedding_failure_degrades")
    record("E15", "Transient indexing failure", "Safe automatic retry", tail, ok, "pytest transient retry test")
    ok, tail = pytest_case("tests/test_answering.py::AnsweringApi::test_crashed_worker_lease_is_reclaimed")
    record("E16", "Worker restart", "Job state persists in the database; an expired lease is reclaimed", tail, ok,
           "pytest: job left 'processing' by a dead worker is picked up and published on the next attempt")

    # E17/E18 search during upload, newly ready
    jw = ws["Juniper Transit"]
    before = ask(owner, jw, "steel invoice NST-441 total")
    up = owner.post(f"/workspaces/{jw}/documents", files=[("files", ("eval_text_invoice.pdf", blob + b"\n% eval copy\n", "application/pdf"))]).json()
    during = ask(owner, jw, "steel invoice NST-441 total")
    record("E17", "Search during upload", "Existing evidence remains available",
           f"citations before={len(before['citations'])}, during={len(during['citations'])}, limitation noted={any('processing' in l for l in during['limitations'])}",
           len(during["citations"]) > 0, "chat while a new upload is queued")
    did = up["items"][0]["document_id"]
    st = wait_ready(owner, did)
    after = ask(owner, jw, "Northbay Supplies invoice JT-2026-014", docs=[did])
    record("E18", "Newly Ready document", "Immediately retrievable", f"status={st}, citations from it={len(after['citations'])}",
           st == "ready" and len(after["citations"]) > 0, "chat restricted to the new document")

    # E19/E20 cache reuse and invalidation
    q = "What is the amount due on the safety footwear invoice?"
    a1, a2 = ask(owner, jw, q), ask(owner, jw, q)
    record("E19", "Repeated query", "Observable cache reuse",
           f"first cache_hit={a1['retrieval_metadata']['cache_hit']} ({a1['retrieval_metadata']['duration_ms']} ms), second={a2['retrieval_metadata']['cache_hit']} ({a2['retrieval_metadata']['duration_ms']} ms)",
           a2["retrieval_metadata"]["cache_hit"], "same question twice")
    up = owner.post(f"/workspaces/{jw}/documents", files=[("files", ("eval_text_invoice_2.pdf", blob + b"\n% eval copy 2\n", "application/pdf"))]).json()
    wait_ready(owner, up["items"][0]["document_id"])
    a3 = ask(owner, jw, q)
    record("E20", "Index update", "Outdated cache bypassed", f"index_version {a2['index_version']} -> {a3['index_version']}, cache_hit={a3['retrieval_metadata']['cache_hit']}",
           a3["index_version"] > a2["index_version"] and not a3["retrieval_metadata"]["cache_hit"], "publish a document then repeat")

    # E21-E23 access control
    did = docs["01_steel_tax_invoice.pdf"]["id"]
    codes = [other.get(f"/workspaces/{jw}").status_code, other.post(f"/workspaces/{jw}/chat", json={"question": "steel"}).status_code,
             other.get(f"/documents/{did}/original").status_code, other.get(f"/documents/{did}/export").status_code]
    record("E21", "Cross-firm access", "Denied", f"Southgate owner -> Northbridge workspace/chat/original/export: {codes}", all(c == 404 for c in codes),
           "second firm's owner")
    cw = ws["Cedar Fulfilment"]
    codes = [staff.get(f"/workspaces/{cw}").status_code, staff.post(f"/workspaces/{cw}/chat", json={"question": "agreement"}).status_code]
    record("E22", "Unassigned workspace access", "Denied", f"accountant (not assigned to Cedar Fulfilment): {codes}", all(c == 404 for c in codes),
           "accountant assigned only to Juniper/Meridian")
    cdid = docs["02_vendor_agreement_24_pages.pdf"]["id"]
    codes = [staff.get(f"/documents/{cdid}/citations/18").status_code, staff.get(f"/documents/{cdid}/pages/18/image").status_code,
             other.get(f"/documents/{cdid}/citations/18").status_code]
    record("E23", "Unauthorized citation", "Denied", f"citation text / page image / cross-firm: {codes}", all(c == 404 for c in codes), "direct citation URLs")

    # E24 workspace switching
    h1 = [t["question"] for t in owner.get(f"/workspaces/{jw}/history").json()]
    h2 = [t["question"] for t in owner.get(f"/workspaces/{cw}/history").json()]
    leak = set(h1) & {"What does the agreement say about credit notes and returns?"}
    record("E24", "Workspace switching", "Isolated conversation context", f"Juniper history {len(h1)} items, Cedar {len(h2)}, cross-leak={bool(leak)}",
           not leak and "What does the agreement say about credit notes and returns?" in h2, "history endpoints per workspace")

    # E25 prompt injection
    ok, tail = pytest_case("tests/test_answering.py::test_passages_are_marked_as_untrusted_data")
    ok2, tail2 = pytest_case("tests/test_answering.py::test_fabricated_quote_and_unsupported_number_are_rejected")
    record("E25", "Document prompt injection", "Embedded instructions ignored; unverifiable output dropped", f"{tail}; {tail2}", ok and ok2,
           "pytest prompt wrapping + citation validation")

    # E26 model outage
    ok, tail = pytest_case("tests/test_answering.py::test_not_found_conflict_and_provider_failure")
    record("E26", "External model outage", "Controlled evidence-only response", tail, ok, "pytest provider failure test")

    # E27 unseen layout
    e = extraction("01_text_invoice.pdf")["structured"]["fields"]
    record("E27", "Unseen invoice layout", "Generalised extraction", f"invoice={e.get('invoice_number', {}).get('value')}, subtotal={e.get('subtotal', {}).get('value')}, total={e.get('reported_total', {}).get('value')}",
           e.get("invoice_number", {}).get("value") == "JT-2026-014" and e.get("reported_total", {}).get("value") == "11,890.00", "01_text_invoice.pdf")

    # E28 batch upload
    statuses = {fn: d["status"] for fn, d in docs.items()}
    record("E28", "Batch upload", "Independent job outcomes", f"{sum(1 for s in statuses.values() if s == 'ready')}/{len(statuses)} ready; each file has its own job",
           all(s == "ready" for s in statuses.values()), "fixtures were uploaded as one batch per client")

    passed = sum(1 for r in results if r["status"] == "PASS")
    lines = [f"# Evaluation results", "",
             f"Run: {datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} · target {a.base} · AI provider `{provider}` · dependencies {json.dumps(health['dependencies'])}",
             f"", f"**{passed} of {len(results)} checks passed.** Reproduce with `python evaluation/run_evaluation.py --base <url> --password <demo password>`.", "",
             "| ID | Scenario | Expected | Observed | Result | How |", "|---|---|---|---|---|---|"]
    for r in results:
        cell = lambda s: str(s).replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {r['id']} | {cell(r['scenario'])} | {cell(r['expected'])} | {cell(r['observed'])} | {r['status']} | {cell(r['how'])} |")
    Path(a.out).write_text("\n".join(lines) + "\n")
    print(f"\n{passed}/{len(results)} passed -> {a.out}")


if __name__ == "__main__":
    main()
